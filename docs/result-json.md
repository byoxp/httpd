# result.json の形式

形式の正は byoxp/byox の [specs/result-json.md](https://github.com/byoxp/byox/blob/main/specs/result-json.md)（schema_version=2 の単一仕様）。この文書には、この教材固有の事項だけを書く。

`make test` と `python3 tests/grade.py` は同じ採点を実行し、リポジトリ直下の `result.json` を UTF-8 の JSON で更新する。GitHub Actions では同じファイルを `result` Artifact に保存する。

## この教材固有の事項

| 項目 | 値 |
| --- | --- |
| `project` | `build-your-own-http-server` |
| ステージ ID | `"01-tcp-listen"` 〜 `"05-concurrency-keepalive"`（教材順） |
| `grader_version` | grade.py の `GRADER_VERSION`（現在 `2.0`） |
| `run.environment` | GitHub Actions では `github-actions`、他の CI では `other-ci`、それ以外は `local` |
| `run.commit` | `GITHUB_SHA`、無ければ `git rev-parse HEAD`、どちらも取れなければ `null` |
| tests の `expected` / `actual` | 期待した HTTP ステータス・ボディ・ヘッダーと、実際に観測した値。ビルド失敗時は `null` |

## 終了コード

`summary.status` が `pass` のとき 0、それ以外は 1。
