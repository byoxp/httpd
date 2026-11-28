# Stage 2: リクエスト行のパースとルーティング

## 学習目標

- HTTP リクエストの最初の行（リクエストライン）をパースし、メソッド・リクエストターゲット・HTTP バージョンを取り出す。
- パスとメソッドに応じて異なるステータスコードとボディを返すルーティングを実装する。
- 不正なリクエストに対するバリデーションとエラーレスポンスを実装する。

## 前提知識

- Stage 1 の完了
- C 文字列操作（`strstr`, `strchr`, `strncmp`, `strcmp` 等）

## 仕様（入出力契約）

### リクエストのパース

HTTP リクエストラインは以下の形式に従う。

```text
METHOD SP REQUEST-TARGET SP HTTP-VERSION CRLF
```

- 例: `GET /health HTTP/1.1\r\n`
- `HTTP-VERSION` は `HTTP/1.0` または `HTTP/1.1` を受け付ける。
- リクエストヘッダ終端 `\r\n\r\n` までを受信して処理する。

### ルーティング（`GET` メソッド）

| パス | ステータス | `Content-Type` | レスポンスボディ |
| :--- | :--- | :--- | :--- |
| `/` | `200 OK` | `text/plain` | `Hello, World!` |
| `/health` | `200 OK` | `text/plain` | `ok` |
| `/echo/<text>` | `200 OK` | `text/plain` | `<text>`（例: `/echo/hello` なら `hello`） |
| 上記以外 | `404 Not Found` | `text/plain` | 任意のエラーメッセージ（空でも可） |

- すべてのレスポンスに正しい `Content-Length` ヘッダを含めること。

### エラー・境界条件

- **未対応メソッド**: `GET` 以外のメソッド（例: `DELETE`, `PUT` など。ただし Stage 4 で `POST /echo` を扱うため、`POST` も Stage 2 時点では `405 Method Not Allowed`）に対しては `405 Method Not Allowed` を返す。
- **不正なリクエストライン**:
  - スペース区切りの 3 要素に分解できない場合
  - パスが `/` で始まらない場合
  - HTTP バージョンが `HTTP/1.` で始まらない場合（例: `INVALID` や `HTTP/2.0`）
  → いずれも `400 Bad Request` を返す。
- `/echo/`（`<text>` が空）の場合は、`200 OK` で空ボディ（`Content-Length: 0`）または `404 Not Found` のどちらでもよいが、`Content-Length` が実ボディ長と一致していること。テストでは `/echo/<non-empty>` を検証する。

## 実装ヒント

- まず受信バッファから最初の `\r\n` までを切り出してリクエストラインとし、残りをヘッダ部として扱うと後のステージで拡張しやすくなります。
- `strncmp(path, "/echo/", 6) == 0` でプレフィックス判定ができます。
- レスポンス送信用の共通ヘルパー関数（ステータスコード、ステータスメッセージ、Content-Type、ボディ、ボディ長を受け取る）を作るとコードが整理されます。

## 確認例

```bash
curl -i http://127.0.0.1:8080/health
curl -i http://127.0.0.1:8080/echo/byohttp
curl -i http://127.0.0.1:8080/nonexistent
curl -i -X DELETE http://127.0.0.1:8080/
```

## 合格条件

- `/`, `/health`, `/echo/<text>` が期待通りのステータスとボディを返すこと。
- 存在しないパスに `404`、未対応メソッドに `405`、不正なリクエストに `400` を返すこと。
