"""Sphinx拡張: 記事のサブタイトルを設定する ``subtitle`` ディレクティブ。

使い方（タイトル直後に置く）::

    記事タイトル
    ============

    .. subtitle:: vol.1 armv6のlocalproxyビルド編

タイトル直下に ``<p class="article-subtitle">`` として表示する。
サブタイトルはタイトル(<title>・一覧・OGP)には含まれない。
"""

from docutils import nodes
from docutils.parsers.rst import Directive
from sphinx.application import Sphinx


class SubtitleDirective(Directive):
    has_content = False
    required_arguments = 1
    final_argument_whitespace = True

    def run(self):
        text = self.arguments[0].strip()
        para = nodes.paragraph(text, text, classes=['article-subtitle'])
        return [para]


def setup(app: Sphinx) -> dict:
    app.add_directive('subtitle', SubtitleDirective)
    return {
        'version': '1.0',
        'parallel_read_safe': True,
        'parallel_write_safe': True,
    }
