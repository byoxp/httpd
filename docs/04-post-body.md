# Stage 4: リクエストボディと POST /echo

## 学習目標

- HTTP リクエストヘッダをパースし、`Content-Length` を取得する（ヘッダ名は大文字・小文字を区別しない）。
- ヘッダ終端 `\r\n\r\n` の直後に続くリクエストボディを、`Content-Length` で指定されたバイト数だけ正確に読み取る。
- `POST /echo` エンドポイントを実装する。

## 前提知識

- Stage 3 の完了
- `strcasecmp` / `strncasecmp` による大文字小文字を区別しない文字列比較

## 仕様（入出力契約）

### `POST /echo` の振る舞い

- メソッドが `POST`、パスが `/echo` のリクエストを受け付ける。
- リクエストヘッダから `Content-Length` を検索する（`Content-Length`, `content-length`, `CONTENT-LENGTH` 等すべて同一視する）。
- 指定されたバイト数（0 以上）のリクエストボディを読み取り、`200 OK` で受け取ったボディをそのまま返す。
  - `Content-Length` ヘッダにはボディのバイト数を設定する。
  - `Content-Type` は `application/octet-stream` または `text/plain` とする（リクエストに `Content-Type` があればそれを使ってもよい）。
- `Content-Length: 0` の場合は空ボディ（0 バイト）で `200 OK` を返す。

### エラー・境界条件

- `POST /echo` で `Content-Length` ヘッダが存在しない、または非負整数として不正な値（負数、数値以外、空文字）の場合は **`400 Bad Request`** を返す。
- `POST` メソッドで `/echo` 以外のパスが指定された場合は **`404 Not Found`** を返す。
- `GET`, `POST` 以外のメソッド（例: `PUT`, `DELETE`）は引き続き **`405 Method Not Allowed`** を返す。
- 初回の `recv` でヘッダと一緒にボディの一部（または全部）が同時に届く場合も、逆にヘッダの後でボディが遅れて届く場合も、過不足なく `Content-Length` バイト読み取れること。

## 実装ヒント

- 最初の `recv` ループで `\r\n\r\n` を検出したとき、その `\r\n\r\n` より後ろにすでに読み込まれているバイト列が「ボディの先頭部分」です。この残余バイト数を差し引いて、不足分だけ追加で `recv` する必要があります。
- ヘッダ行のパースは 1 行ずつ `\r\n` で区切り、`:` の位置で名前と値に分割し、値の先頭の空白（` ` や `\t`）をスキップして `strtol` で変換します。

## 確認例

```bash
curl -i -X POST -d "hello post body" http://127.0.0.1:8080/echo
curl -i -X POST http://127.0.0.1:8080/echo   # Content-Length なし / 0 の確認
```

## 合格条件

- 通常ボディ、複数回 `recv` に分かれるボディ、空ボディ (`Content-Length: 0`)、小文字ヘッダ (`content-length`) のすべてで `POST /echo` が正しく動作すること。
- `Content-Length` 欠落・不正値に対して `400`、`POST /unknown` に対して `404` を返すこと。
