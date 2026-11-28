# Build Your Own HTTP Server (PoC)

C11 と POSIX API を使って、ゼロから HTTP/1.1 サーバーを段階的に実装する教材プロジェクトです。

## 必要環境

- C11 対応コンパイラ (`gcc` または `clang`)
- `make`
- `python3` (自動採点スクリプト `tests/grade.py` の実行に使用)
- POSIX 互換環境 (Linux / macOS)

## 使い方

### ビルド

```bash
make build
```

`build/byohttp` が生成されます。

### サーバーの手動起動

```bash
./build/byohttp [port] [docroot]
```

- `port`: リッスンする TCP ポート番号（省略時は `8080`）
- `docroot`: 静的ファイルのルートディレクトリ（省略時は `.`）

### 自動採点

```bash
make test
```

`make build` を実行した後、全ステージの採点を行い、結果を `result.json` に出力します。
特定のステージだけ確認したい場合は以下のように実行できます。

```bash
python3 tests/grade.py --stage 01-tcp-listen
```

## ステージ構成

1. [Stage 1: TCP ソケットの待ち受けと最小レスポンス](docs/01-tcp-listen.md)
2. [Stage 2: リクエスト行のパースとルーティング](docs/02-request-routing.md)
3. [Stage 3: 静的ファイル配信と Content-Type](docs/03-static-files.md)
4. [Stage 4: リクエストボディと POST /echo](docs/04-post-body.md)
5. [Stage 5: 並行処理と Keep-Alive 接続](docs/05-concurrency-keepalive.md)

採点結果の出力仕様は [docs/result-json.md](docs/result-json.md) を参照してください。

## 編集対象

- 実装は [src/main.c](src/main.c) から開始してください（必要に応じてファイルを分割する場合は `Makefile` も更新してください）。
- `tests/grade.py` や `docs/` の仕様は採点契約として扱われます。
