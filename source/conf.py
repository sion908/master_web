# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information

import os

project = 'sion908 lab'
copyright = '2026, sion908 lab'
author = 'sion908'

# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = [
    'ablog',
    'sphinx_design',
    'sphinxemoji.sphinxemoji',
    'sphinxext.opengraph',
    'sphinx_nekochan',
    'twitter_directive',
    'ogp_card_directive',
    'sphinx_sitemap',
    'lazy_images',
    'article_blocks',
    'subtitle_directive',
]

templates_path = ['_templates']
exclude_patterns = ['_build', 'Thumbs.db', '.DS_Store']

language = 'ja'

# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

html_theme = 'default'
html_title = 'sion908 lab Blog'
html_static_path = ['_static']
html_extra_path = ['_extra']
# Google Analytics (GA4): GitHub Actions(本番デプロイ)のビルド時のみ有効。
# ローカルビルドでは計測しない。ローカルで確認したい場合は GA_ENABLE=1 を付ける。
_ga_enabled = os.environ.get('GITHUB_ACTIONS') == 'true' or os.environ.get('GA_ENABLE') == '1'
html_context = {
    'google_analytics_id': 'G-QVV2D2DZZD' if _ga_enabled else '',
}

# SphinxデフォルトUI要素の除去（AdSense対策: ブログらしさを出す）
html_show_sourcelink = False  # 「ソースコードを表示」リンクを非表示
html_copy_source = False      # ソースファイルのコピーを無効化
html_use_index = False        # 索引ページを無効化
html_baseurl = 'https://sion908.tech/'
sitemap_url_scheme = "{link}"
sitemap_show_lastmod = True

sitemap_excludes = [
    "search.html",
    "genindex.html",
    "blog/drafts.html",
    "blog/archive.html",
    "blog/[0-9][0-9][0-9][0-9].html",
    "blog/tag.html",
    "blog/tag/*",
    "blog/author.html",
    "blog/author/*",
    "blog/location.html",
    "blog/location/*",
    "blog/language.html",
    "blog/language/*",
]

# Ablog configuration
blog_title = 'sion908 lab Blog'
blog_baseurl = 'https://sion908.tech/blog'
blog_feed_fulltext = True
blog_feed_subtitle = 'Technical blog by Sion908'
blog_default_author = 'sion908'
blog_authors = {
    'sion908': ('sion908', 'sionn908@gmail.com'),
}
blog_tagcloud = True

# Font Awesome for icons
html_css_files = [
    'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css',
]

# Custom CSS
html_css_files.append('custom.css')

# OpenGraph configuration
ogp_site_url = 'https://sion908.tech'
ogp_description = 'Sion908の技術ブログ。Python、Web開発、クラウド技術などの記事を公開しています。'
ogp_description_length = 200  # 本文からの抽出文字数（:og:description:がある場合は無視されるはず）

# matplotlibに日本語フォントを登録
import os
import sys
from pathlib import Path
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt

# カスタム拡張機能のパスを追加
sys.path.insert(0, str(Path(__file__).parent / '_ext'))

# フォントファイルの絶対パスを取得
font_path = Path(__file__).parent / "_static" / "fonts" / "HackGen35-Regular.ttf"
if font_path.exists():
    # matplotlibにフォントを登録
    fm.fontManager.addfont(str(font_path))
    # フォントファミリ名を取得
    font_prop = fm.FontProperties(fname=str(font_path))
    font_family = font_prop.get_name()
else:
    # フォントが見つからない場合はフォールバック
    font_family = "DejaVu Sans"

# matplotlibのフォントサイズをグローバルに設定（OGP画像のタイトルが入りきらない対策）
plt.rcParams['font.size'] = 12  # デフォルトより小さく

ogp_social_cards = {
    "enable": True,  # sphinxext-opengraphを使用
    "image_mini": "./_static/sion_rounded.png", # 右下のデフォルトロゴ(目)を独自の画像(角丸)に置き換え
    "font": font_family, # matplotlibに登録したフォントファミリ名を使用
    "line_color": "#968ABD", # アクセントラインの色
    "description_max_length": 160, # 説明文の最大文字数（はみ出し防止）
    "page_title_max_length": 60, # ページタイトルの最大文字数（はみ出し防止）
}

# sphinx-nekochan フッター設定
nekochan_footer = {
    "text": "sion908.tech",
    "link": "https://sion908.tech",
    "target": "_blank",
}


def deduplicate_sitemap(app, exception):
    if exception:
        return

    from xml.etree import ElementTree

    sitemap_path = Path(app.outdir) / app.config.sitemap_filename
    if not sitemap_path.exists():
        return

    namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    tree = ElementTree.parse(sitemap_path)
    root = tree.getroot()
    seen = set()

    for url in list(root):
        loc = url.find("sm:loc", namespace)
        if loc is None or loc.text in seen:
            root.remove(url)
            continue
        seen.add(loc.text)

    tree.write(sitemap_path, xml_declaration=True, encoding="utf-8", method="xml")

# Post configuration (ablog)
fontawesome = {
    'github': 'fab fa-github',
    'twitter': 'fab fa-twitter',
    'linkedin': 'fab fa-linkedin',
}

# --- Monkey Patch for sphinxext-opengraph ---
# OGPソーシャルカード（PNG画像）と og:description のテキストを
# 本文ではなく .. meta:: :description: から取得するように差し替える。
# __init__.py は起動時に `from ._description_parser import get_description` で
# ローカル変数に束縛するため、モジュール側だけでなく __init__ 側も差し替える。
import docutils.nodes
import sphinxext.opengraph._description_parser as ogp_desc
import sphinxext.opengraph as ogp_init
import sphinx_sitemap
from queue import Queue

original_get_desc = ogp_desc.get_description

def custom_get_description(doctree, length, known_titles):
    # .. meta:: ディレクティブの description を優先的に取得
    for node in doctree.traverse(docutils.nodes.meta):
        if node.get('name') == 'description':
            return node.get('content')
    # なければ元の挙動（本文からの抽出）にフォールバック
    return original_get_desc(doctree, length, known_titles)

# モジュールの参照とその利用元の両方を置き換える
ogp_desc.get_description = custom_get_description
ogp_init.get_description = custom_get_description


def _safe_record_builder_type(app):
    builder = getattr(app, "builder", None)
    if builder is None:
        return
    builder.env.is_directory_builder = type(builder).__name__ == "DirectoryHTMLBuilder"
    builder.env.app.sitemap_links = Queue()


sphinx_sitemap.record_builder_type = _safe_record_builder_type


def setup(app):
    app.connect("build-finished", deduplicate_sitemap, priority=900)
