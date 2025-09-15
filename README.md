# DJ2GO2 → micro:bit BLE Bridge (v1)

Numark DJ2GO2 Touch のMIDIイベントを、BLE (Nordic UART Service) 経由で micro:bit に送るためのツール群とサンプルです。  
デフォルト動作は BLE 連携（micro:bit制御）。起動引数 `-w` を付けると Web UI モード（SSE + WEBrick）に切り替えられます。

構成:
- Ruby
  - `midim/src/midim.rb` … MIDIフレーミング（Running status対応）
  - `midim/src/dj2go2.rb` … DJ2GO2入力、DRb配信、BLEブリッジ起動（デフォルト）、`-w` でWeb UI起動
  - `midim/src/keynote.rb`, `midim/src/dot_textbringer.rb` … 参考用
- Python
  - `midim/tools/ble_bridge.py` … 標準入力の1行をそのままBLE UART(NUS)へ書き込み（bleak利用）
  - オプション: `--auto-rx`（RX特性の自動検出）, `--newline {lf|crlf}`, `--tx-notify`（通知購読）
- micro:bit (MakeCode)
  - `midim/microbit/microbit-DJBOB.js` … BLE UARTで受信したCSVを解析し、仕様に沿って動作

## 1. 要件

- macOS（CoreBluetooth）
- Ruby 2.7+（推奨）
  - Gems: `unimidi`, `driq`（WEBrick/DRbは標準）
- Python 3.8+（BLEブリッジ）
  - pip: `bleak`
- micro:bit（v1/v2）＋ MakeCode（Bluetooth UARTサービスを利用）

インストール例:
```bash
# Ruby
gem install unimidi
gem install driq

# Python
python3 -m pip install --upgrade pip
python3 -m pip install bleak
```

## 2. micro:bit 側ファーム（MakeCode）

- MakeCode (Blocks/JavaScript) で `midim/microbit/microbit-DJBOB.js` の内容を貼り付け、HEXを生成して micro:bit に書き込みます。
- 本スクリプトは `bluetooth.startUartService()` を呼び、UARTの区切りを NewLine に統一して受信します。

編集ポイント:
- 冒頭に `let tankID = 0` を定義（偶数/奇数でJOGの動作分岐に利用）。必要に応じて値を変更。

## 3. micro:bit 側のプロトコルと動作（v1仕様）

BLE UARTで受け取る行は CSV: `st0,st1,v`（改行で1メッセージ）。値に応じて動作を変えます。

- 横スライダー: `191,8,v`
  - v < 0 または v > 127 → stopMovement()
  - 0..50 → moveForward()
  - 50..77 → stopMovement()
  - 77..127 → moveBackward()
- 左縦スライダー: `176,9,v` → ArmLeft(v)
- 右縦スライダー: `177,9,v` → ArmRight(v)
- 左JOG: `176,6,1` → tankID 偶数なら turnRight(100)
- 左JOG: `176,6,127` → tankID 偶数なら turnLeft(100)
- 右JOG: `177,6,1` → tankID 奇数なら turnRight(100)
- 右JOG: `177,7,127` → tankID 奇数なら turnLeft(100)
- 左数字キー: `148,n,127` → `n == tankID` の時 banzai()（ArmLeft(150), ArmRight(150)）
- BROWSE Push: `159,6,127` → stopMovement()
- 上記に該当しないメッセージ → stopMovement()

可視化（サンプルUI）:
- moveForward: 北矢印
- moveBackward: 南矢印
- turnLeft: 西矢印
- turnRight: 東矢印
- stopMovement: 四角
- ArmLeft/ArmRight: 簡易バー表示（0..127を描画）

## 4. micro:bit のアドレス（または名前）の取得

アドレス(UUID様)指定が確実です。スキャンツールを同梱しています。

```bash
cd midim/microbit
python find_microbit.py --timeout 12 --list-all
# Candidates に出た Address を控える（例: 0F158426-702F-4B0A-C8BE-8B1B70C3A9CF）
```

ヒント:
- micro:bit 側ファームで `bluetooth.startUartService()` を有効にする
- 他デバイスと接続中だと書き込みに失敗します。接続競合がない状態で

## 5. ブリッジ単体テスト（PC → micro:bit）

micro:bitが受信・表示できるか先にテストします。

```bash
cd midim/tools
python ble_bridge.py --address "YOUR-ADDRESS" --verbose --auto-rx --newline lf

# 端末で入力してEnter（行ごとに送信）
TEST
191,8,0
191,8,60
191,8,100
```

注意:
- 書き込みは write-without-response（デフォルト）。`--write-response` は使いません。
- 改行はまず `--newline lf` を使い、環境で不安定な場合のみ `--newline crlf` を試します。
- `--auto-rx` により NUS サービス内の書込み可能特性を自動選択します。

## 6. 本運用（DJ2GO2 → BLE → micro:bit）

1) 環境変数の設定（アドレス指定）
```bash
cd midim
export MICROBIT_ADDRESS="YOUR-ADDRESS"
# 任意: export PYTHON=".../venv/bin/python"
# 任意: export BLE_VERBOSE=1
```

2) 実行（デフォルト = BLE/micro:bit モード）
```bash
ruby src/dj2go2.rb
```

- Ruby側は DJ2GO2 のMIDIを読み、各メッセージを CSV "st0,st1,v\n" でブリッジ経由で micro:bit に送ります。

3) Web UI モード（SSEで可視化）
```bash
ruby src/dj2go2.rb -w
# ブラウザ: http://localhost:8086/
# ポート変更: WEBUI_PORT=8087 ruby src/dj2go2.rb -w
```

## 7. 開発メモ

- `midim/src/dj2go2.rb`
  - `-w` で Web UI を起動、引数なしは BLE/micro:bit モード
  - BLEブリッジ起動時に `--auto-rx` を付けて特性の差異に対応
- `midim/tools/ble_bridge.py`
  - `--auto-rx` で NUS 内の RX（write / write-without-response）を自動選択
  - `--newline lf|crlf`
  - `--tx-notify`（必要なら通知購読）※micro:bitのNUS TX notifyは環境により未対応のことがあります
- 文字列は改行で1メッセージ。micro:bit側は `serial.delimiters(Delimiters.NewLine)` で統一
- 末尾の `\r` を受信したら除去してから CSV 解析

## 8. トラブルシューティング

- 接続はできるが「Writing is not permitted」:
  - write-with-responseが未対応。`--write-response` なしで送信（write-without-response）
- 受信イベントが発火しない:
  - onUartDataReceived と uartReadUntil の区切りを `serial.delimiters(Delimiters.NewLine)` で統一
  - 改行はまず `--newline lf`、必要時 `--newline crlf`
- 名前が取得できない / 接続不安定:
  - アドレス指定（`MICROBIT_ADDRESS`）を使う
  - 他デバイスで接続中だと書き込みに失敗するので切断
- まずは経路確認:
  - micro:bit側で受信文字列をそのまま `basic.showString(s)` で表示させる
  - 表示確認後に CSV の条件分岐へ戻す

## 9. ライセンス

See `midim/LICENSE`（必要に応じて更新）。
