# Stage 1: TCP ソケットの待ち受けと最小レスポンス

## 学習目標

- POSIX ソケット API を使って IPv4 TCP サーバーソケットを作成し、指定されたポートで接続を待ち受ける。
- `SO_REUSEADDR` を設定し、サーバー再起動時の `Address already in use` を防ぐ。
- クライアントからの HTTP リクエストを受信し、最小限の HTTP/1.1 レスポンスを返して接続を閉じるループを実装する。

## 前提知識

- C11 の基本構文、ポインタ、構造体
- POSIX システムコール (`socket`, `setsockopt`, `bind`, `listen`, `accept`, `recv`/`read`, `send`/`write`, `close`)

## 仕様（入出力契約）

### コマンドライン引数

```text
./build/byohttp [port] [docroot]
```

- `port`: 待ち受ける TCP ポート番号（1〜65535、省略時は `8080`）。不正な値の場合は標準エラー出力へエラーを出力し、終了コード非 0 で終了する。
- `docroot`: Stage 3 以降で使用する静的ファイルルート（省略時は `.`）。

### サーバーの振る舞い

1. 指定された `port`（`INADDR_ANY` または `127.0.0.1` から接続可能）で TCP 接続を待ち受ける。
2. 1回のリクエストを処理した後も終了せず、次のクライアント接続を受け付け続ける。
3. クライアントからデータ（HTTP リクエスト、終端 `\r\n\r\n` を含む）を受信したら、以下の固定レスポンスを返す。

```http
HTTP/1.1 200 OK\r\n
Content-Type: text/plain\r\n
Content-Length: 13\r\n
Connection: close\r\n
\r\n
Hello, World!
```

- ステータスコードは `200`、レスポンスボディは `Hello, World!`（13バイト、末尾改行なし）とする。
- ヘッダの並び順は任意だが、`Content-Length: 13` を含めること。
- レスポンス送信後はクライアントソケットを閉じる（Stage 5 で Keep-Alive に対応するまでは 1 接続 1 リクエスト）。

### 境界条件・失敗時の動作

- `socket()`, `bind()`, `listen()` が失敗した場合は、標準エラー出力にエラーメッセージを出力し、終了コード非 0 で終了する。
- クライアントが何も送らずにすぐ切断した場合でも、サーバープロセス自体はクラッシュせずに次の接続を待ち続けること。

## 実装ヒント

- `struct sockaddr_in` をゼロ初期化（`memset`）し、`sin_family = AF_INET`, `sin_addr.s_addr = htonl(INADDR_ANY)`, `sin_port = htons((uint16_t)port)` を設定します。
- `setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt))` を `bind` の前に呼び出します。
- `write` / `send` は要求したバイト数すべてを一度に書き込むとは限らないため、全バイト送信するループを用意すると安全です。
- リクエストが複数回の `recv` に分かれて届く場合に備え、`\r\n\r\n` が見つかるか接続が閉じられるまで読み込むと次のステージにもつながります。

## 確認例

```bash
./build/byohttp 8080 &
curl -i http://127.0.0.1:8080/
```

## 合格条件

- 指定ポートでサーバーが起動し、接続を受け付けること。
- 連続した複数回のリクエストすべてに対して `200 OK` と `Hello, World!`（`Content-Length: 13`）が返ること。
