import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as rds from 'aws-cdk-lib/aws-rds';
import * as scheduler from 'aws-cdk-lib/aws-scheduler';
import { Construct } from 'constructs';

/**
 * Aurora MySQL (serverless) 検証用スタック。
 * - 既存のデフォルトVPCを使う(NAT Gatewayを作らない)
 * - 最小0 ACU(auto-pause有効)、最大4 ACU、ライター1台
 * - 接続元はSession Manager経由のEC2。DBは非公開
 */
export class AuroraServerlessStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    const vpc = ec2.Vpc.fromLookup(this, 'DefaultVpc', { isDefault: true });

    const clientSg = new ec2.SecurityGroup(this, 'ClientSg', {
      vpc,
      description: 'Experiment client EC2',
    });
    const dbSg = new ec2.SecurityGroup(this, 'DbSg', {
      vpc,
      description: 'Aurora serverless experiment DB',
    });
    dbSg.addIngressRule(clientSg, ec2.Port.tcp(3306), 'MySQL from client EC2');

    const cluster = new rds.DatabaseCluster(this, 'Cluster', {
      engine: rds.DatabaseClusterEngine.auroraMysql({
        version: rds.AuroraMysqlEngineVersion.of('8.0.mysql_aurora.3.13.0', '8.0'),
      }),
      credentials: rds.Credentials.fromGeneratedSecret('admin'),
      defaultDatabaseName: 'exp',
      writer: rds.ClusterInstance.serverlessV2('writer', {
        publiclyAccessible: false,
      }),
      serverlessV2MinCapacity: 0,
      serverlessV2MaxCapacity: 4,
      serverlessV2AutoPauseDuration: cdk.Duration.minutes(5),
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      securityGroups: [dbSg],
      // 検証用。destroyで完全に消す
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      deletionProtection: false,
      backup: { retention: cdk.Duration.days(1) },
    });

    const role = new iam.Role(this, 'ClientRole', {
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore'),
      ],
    });
    cluster.secret!.grantRead(role);

    const client = new ec2.Instance(this, 'Client', {
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      associatePublicIpAddress: true, // SSMエンドポイント到達用。インバウンドは開けない
      instanceType: new ec2.InstanceType('t4g.micro'),
      machineImage: ec2.MachineImage.latestAmazonLinux2023({
        cpuType: ec2.AmazonLinuxCpuType.ARM_64,
      }),
      securityGroup: clientSg,
      role,
      requireImdsv2: true,
    });
    client.addUserData('dnf install -y mariadb1011-client-utils jq python3-pip || dnf install -y mariadb105 jq');


    // 最小ACUを時刻で切り替えるEventBridge Scheduler(検証用の1回限り実行)。
    // -c scaleToZeroAt=2026-12-30T20:17:00 -c scaleToHalfAt=2026-12-30T20:21:00 (JST) で指定する
    const schedulerRole = new iam.Role(this, 'SchedulerRole', {
      assumedBy: new iam.ServicePrincipal('scheduler.amazonaws.com'),
    });
    schedulerRole.addToPolicy(
      new iam.PolicyStatement({
        actions: ['rds:ModifyDBCluster'],
        resources: [cluster.clusterArn],
      }),
    );
    const addMinCapacitySchedule = (name: string, at: string | undefined, minCapacity: number) => {
      if (!at) return;
      new scheduler.CfnSchedule(this, name, {
        scheduleExpression: `at(${at})`,
        scheduleExpressionTimezone: 'Asia/Tokyo',
        flexibleTimeWindow: { mode: 'OFF' },
        target: {
          arn: 'arn:aws:scheduler:::aws-sdk:rds:modifyDBCluster',
          roleArn: schedulerRole.roleArn,
          input: JSON.stringify({
            DbClusterIdentifier: cluster.clusterIdentifier,
            ApplyImmediately: true,
            ServerlessV2ScalingConfiguration: { MinCapacity: minCapacity, MaxCapacity: 4 },
          }),
        },
      });
    };
    addMinCapacitySchedule('ScaleToZero', this.node.tryGetContext('scaleToZeroAt'), 0);
    addMinCapacitySchedule('ScaleToHalf', this.node.tryGetContext('scaleToHalfAt'), 0.5);

    new cdk.CfnOutput(this, 'ClusterId', { value: cluster.clusterIdentifier });
    new cdk.CfnOutput(this, 'ClusterEndpoint', { value: cluster.clusterEndpoint.hostname });
    new cdk.CfnOutput(this, 'SecretArn', { value: cluster.secret!.secretArn });
    new cdk.CfnOutput(this, 'ClientInstanceId', { value: client.instanceId });
  }
}
