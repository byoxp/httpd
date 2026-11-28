# 採点結果 JSON 仕様 (`result.json`)

`make test`（内部で `python3 tests/grade.py` を実行）を実行すると、プロジェクトルートに `result.json` が生成されます。
ローカル環境と GitHub Actions の CI は同一の形式で採点結果を出力します。

## スキーマ (Version 1)

```json
{
  "schema_version": 1,
  "passed": false,
  "build": {
    "passed": true,
    "command": "make build",
    "error": null
  },
  "summary": {
    "total_stages": 5,
    "passed_stages": 0,
    "total_tests": 20,
    "passed_tests": 0
  },
  "stages": [
    {
      "id": "01-tcp-listen",
      "name": "Stage 1: TCP ソケットの待ち受けと最小レスポンス",
      "passed": false,
      "tests": [
        {
          "name": "basic_get_root",
          "passed": false,
          "message": "Server failed to start or listen on port",
          "expected": "200 OK with body 'Hello, World!'",
          "actual": "connection refused"
        }
      ]
    }
  ]
}
```

## フィールド説明

| フィールド | 型 | 説明 |
| :--- | :--- | :--- |
| `schema_version` | `int` | スキーマのバージョン（現在は `1`） |
| `passed` | `bool` | ビルドが成功し、実行したすべてのステージに合格した場合に `true` |
| `build.passed` | `bool` | `make build` が成功したかどうか |
| `build.command` | `string` | 実行したビルドコマンド |
| `build.error` | `string \| null` | ビルド失敗時のエラー出力（成功時は `null`） |
| `summary` | `object` | 実行したステージ数・合格ステージ数・総テスト数・合格テスト数 |
| `stages` | `array` | 各ステージの結果リスト |
| `stages[].id` | `string` | ステージ識別子（例: `01-tcp-listen`） |
| `stages[].name` | `string` | ステージ名 |
| `stages[].passed` | `bool` | 当該ステージ内のすべてのテストが `passed: true` の場合に `true` |
| `stages[].tests` | `array` | 個別テストケースの実行結果 |
| `stages[].tests[].name` | `string` | テストケース識別子 |
| `stages[].tests[].passed` | `bool` | テスト合否 |
| `stages[].tests[].message` | `string` | 結果メッセージ（成功時は `"ok"`、失敗時は理由） |
| `stages[].tests[].expected` | `string` | 期待された振る舞い（任意） |
| `stages[].tests[].actual` | `string` | 実際に観測された振る舞い（任意） |

## 終了コード

- ビルド成功かつ実行した全ステージ・全テストが合格: `0`
- ビルド失敗、または 1 つ以上のテストが失敗: `1`
