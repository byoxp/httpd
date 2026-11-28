# Stage 3: 静的ファイル配信と Content-Type

## 学習目標

- 第 2 引数 `docroot` 配下のファイルを読み込み、HTTP レスポンスとして配信する。
- ファイル拡張子に応じた適切な `Content-Type` を設定する。
- ディレクトリトラバーサル攻撃（`..` を含むパス）を検知して拒否する。

## 前提知識

- Stage 2 の完了
- POSIX ファイル操作（`open`, `fstat`, `read`, `close`, `S_ISREG`）

## 仕様（入出力契約）

### ファイル解決ルール

`GET <path>` を受け取った際、以下の優先順位で処理する。

1. **パストラバーサル検査**: `<path>` に `..` セグメントが含まれる場合（例: `/../etc/passwd`, `/dir/../../secret.txt`）、ファイルシステムへアクセスせず **`403 Forbidden`** を返す。
2. **組み込みパス**:
   - `/health` → Stage 2 と同様に `200 OK` (`ok`)
   - `/echo/<text>` → Stage 2 と同様に `200 OK` (`<text>`)
3. **静的ファイル配信**:
   - `<path>` が `/` の場合は `<docroot>/index.html` を探す。`index.html` が存在すればそれを配信し、存在しなければ Stage 2 互換として `200 OK` (`Hello, World!`) を返す。
   - それ以外の `<path>`（例: `/hello.txt`, `/sub/data.json`）は `<docroot><path>` を探す。
   - 対象が存在し、通常ファイル（`S_ISREG(st.st_mode)`）であれば `200 OK` でファイル内容全体を返す。
   - 存在しない場合、またはディレクトリである場合は **`404 Not Found`** を返す。

### `Content-Type` マッピング

拡張子（大文字小文字を区別しない、または小文字一致）に応じて以下を返す。

| 拡張子 | `Content-Type` |
| :--- | :--- |
| `.html`, `.htm` | `text/html; charset=utf-8`（または `text/html`） |
| `.txt` | `text/plain; charset=utf-8`（または `text/plain`） |
| `.css` | `text/css` |
| `.js` | `application/javascript` |
| `.json` | `application/json` |
| `.png` | `image/png` |
| その他・拡張子なし | `application/octet-stream` |

### 境界条件・バイナリセーフ

- ファイル内に `\0`（NULL バイト）を含むバイナリデータ（画像など）であっても途中で途切れず、`fstat` で得たファイルサイズと一致する `Content-Length` を付けて全バイトを送信すること。
- 大きなファイル（例: 数十 KB〜数百 KB）もチャンク読み込み・送信または十分なバッファで欠損なく配信できること。

## 実装ヒント

- 文字列関数（`strlen`, `strcpy`）でレスポンスボディを扱うと `\0` で切れるため、ボディは `const void *` と `size_t len` のペアで扱い、`send` / `write` で送信します。
- `docroot` の末尾に `/` がある場合とない場合の両方に対応できるよう、パス結合時は重複スラッシュに注意してください。
- `..` の検査は、`..` というパス要素（`/../` や末尾の `/..`）が含まれるかをチェックします。

## 確認例

```bash
mkdir -p /tmp/www
echo "<h1>Hello</h1>" > /tmp/www/index.html
./build/byohttp 8080 /tmp/www &
curl -i http://127.0.0.1:8080/
curl -i --path-as-is http://127.0.0.1:8080/../etc/passwd
```

## 合格条件

- `docroot` 配下のテキスト・HTML・JSON・バイナリファイルが正しい `Content-Type` と `Content-Length` で配信されること。
- 存在しないファイルに `404`、ディレクトリトラバーサルに `403` が返ること。
