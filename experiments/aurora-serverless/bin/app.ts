import * as cdk from 'aws-cdk-lib';
import { AuroraServerlessStack } from '../lib/aurora-serverless-stack';

const app = new cdk.App();
new AuroraServerlessStack(app, 'AuroraServerlessExperiment', {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
});
