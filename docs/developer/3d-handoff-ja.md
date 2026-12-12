# Zombie Escape｜3D移植の引き継ぎ

2026-12-12 時点。基準は `2997218` に3D描画の未コミット変更を加えた作業ツリー。

**共通の3D描画は全40ステージで起動確認済み。キャラクターごとの立体化は途中。**
既存のステージ定義、移動、衝突判定、AIを引き続き使い、プレイ画面に固定角度の透視投影を導入した。全ステージのクリア可否は未検証。

| 確認項目 | 結果 | 確認範囲 |
|---|---|---|
| ステージ定義 | 40件すべて `available=True` | タイトルでは進行に応じたページ解放がある |
| 初期化と初回描画 | 40/40 成功 | シード42、各1回、画面出力なし。タイトルの選択処理を省略 |
| クリアまでの通しプレイ | 未実施 | 途中出現、乗降、救助、脱出、耐久戦の終了を含む |
| 自動テスト | 180件成功 | Python 3.13。投影・マウス座標のテストを含む。全40面の起動確認は別途実施 |

![ステージ4で人物と懐中電灯を確認するために配置を調整した例](../../imgs/perspective.png)

画像はステージ4で人物の位置・向きと懐中電灯の所持数を調整した確認用の場面。通常の開始位置とは異なる。

## 描画対象別の移植状況

| 対象 | 現在の描画 | 残作業・確認点 |
|---|---|---|
| プレイヤー | 頭・胴・手足を立体化。歩行、髪色、肌色、ゾンビ化に対応 | ジャンプ、乗降、ゾンビ化の切り替えを実機確認 |
| 生存者・仲間 | 共通の立体モデル。服色で区別 | 追従中の静止、合流、救助、乗車の見え方 |
| 通常ゾンビ | 立体モデル。前傾姿勢と腕、歩行を表現 | 密集時の重なり、特殊種との見分けやすさ |
| 追跡・壁沿い・列形成・単独行動ゾンビ | 通常ゾンビと共通の立体歩行。赤い鼻、壁側の手首から先の赤、前に伸ばした赤い右腕、単独行動のマーカーを表示 | 密集時の識別と壁際の手の向き |
| 通常ゾンビ犬 | 四足歩行、突進前の伏せ、突進を立体描画 | 第21・23面で突進を確認 |
| 俊敏ゾンビ犬 | 通常型の約8割の体格、立ち耳と暗赤色の背中、赤い口元・足先・尻尾。歩行・突進の足運びは通常型の1.55倍のテンポ | 第31面で通常型との識別を確認 |
| 追跡ゾンビ犬 | 通常型の約1.2倍の体格と赤い鼻。足跡を追うときは頭を上げて走る | 第38面で通常型との識別を確認 |
| 捕獲状態のゾンビ | 既存の2D画像 | 捕獲時の輪郭と姿勢 |
| 巡回ロボット・運搬ロボット | 円盤型と角型の立体車体。上面の紫の方向表示を維持し、積載中の資材は荷台に描画 | プレイヤーの足元、積み降ろし時の表示 |
| 資材 | 結束バンドを巻いた4枚の鋼板。積載中は荷台に合わせて縮小 | 第36・37面で積み降ろしを確認 |
| 車 | コンパクトカーの車体・窓・車輪・前後灯を立体描画。耐久度と無効状態で車体色が変化 | 乗降時と壁際での見え方 |
| 瓦礫 | 高さの異なる4つの破片と断面を描画。損傷に応じて低くなる | 第14面で破壊時の表示を確認 |
| 壁・強化壁・鉄骨 | 側面をポリゴン描画し、上面に既存画像を使用 | 角の切り欠き、損傷、破壊時の当たり判定との整合 |
| 燃料缶・空缶・給油所・懐中電灯・靴・トゲ植物 | 既存の2D画像 | 拾える物、設備、危険物を遠景でも判別できるか確認 |
| 床・特殊地形・演出 | 床に質感と照明を追加。炎、穴、水たまり、移動床、通電、落下などは既存描画を投影 | 危険範囲の境界、動く床の方向、落下の高さ表現 |

## 確認に使えるステージ

シード42で初期化直後の `all_sprites` を集計した。番号は**マップ上に対象が存在した面**を示す。開始時の視界に入るとは限らない。後から出現する対象や別シードでの出現は集計外。仲間は生存者、犬の各亜種は犬にまとめた。

| 対象 | 面数 | ステージ番号 |
|---|---:|---|
| 通常ゾンビ | 34 | 1–7、10–16、18、20–22、24–30、32–40 |
| 追跡ゾンビ | 20 | 6–11、13、17–20、25、27、30、32、34–35、37–39 |
| 壁沿いゾンビ | 12 | 7–10、13、15、19–20、30、34、39–40 |
| 列形成ゾンビ | 6 | 27、30、34–35、37、40 |
| ゾンビ犬 | 11 | 21、23、25、28、31–33、36、38–40 |
| 生存者・仲間 | 17 | 3–4、7、9–10、13、15、19–20、22、25–27、29–30、38、40 |
| 巡回ロボット | 7 | 22–23、25、31、34、37、40 |
| 運搬ロボット | 3 | 36–37、39 |
| 車 | 38 | 1–29、31–39 |
| 瓦礫 | 6 | 14、17–18、20、25、35 |
| 強化壁 | 9 | 18、31–36、38、40 |
| 燃料缶 | 22 | 2–3、6–9、12–25、27、29 |
| 空缶 | 10 | 26、28、31–34、36–39 |
| 給油所 | 10 | 26、28、31–34、36–39 |
| 懐中電灯 | 37 | 1–27、29–37、39 |
| 靴 | 16 | 11–17、26、28、30、33–36、39–40 |
| 資材 | 2 | 36–37 |
| トゲ植物 | 3 | 28–29、35 |

単独行動ゾンビ、捕獲状態、鉄骨は今回の初期配置一覧では確認できなかった。出現条件を調べ、必要に応じてテスト用に配置する。

## 次の作業順（提案）

1. **特殊ゾンビを優先する。** 6・7・8面で追跡と壁沿い、27面で列形成を確認する。既存の種別マーカーを残し、通常種と区別できることを確認する。
2. **犬とロボットの表示を確認する。** 23面で犬と巡回ロボット、36・37面で運搬ロボットと資材を確認する。移動方向と積載状態が読み取れるかを見る。
3. **操作と進行を確認する。** 3面の救助・給油、26面の空缶と給油所、40面の耐久戦を重点的に試す。壁際の敵、乗車中の視点、足元とマウス入力のずれも記録する。
4. **全40面を通しで検証する。** 面ごとにシード、目的達成、終了画面への遷移、描画の異常、再現手順を残す。初回描画の成功とクリア確認を別々に管理する。

## 実装の入口

- [描画順](../../src/zombie_escape/render/core.py) は壁、通常の対象、操作対象の順。手前の壁で敵や拾得物が隠れないようにしている。HUDは投影後に重ねる。
- [透視投影と描画の振り分け](../../src/zombie_escape/render/perspective.py) は俯角36度。新しいモデルは `draw_object()` に分岐を追加する。未対応の対象は末尾で既存画像を描く。
- [人物モデル](../../src/zombie_escape/render/figure.py) の `draw_figure()` が姿勢と配色を決める。新しい姿勢の追加時は当たり判定用の矩形を変更しない。
- [マウス操作](../../src/zombie_escape/screens/gameplay.py) は `ground_offset()` で画面座標を床面へ戻す。カメラ変更時は[投影テスト](../../tests/test_perspective.py)も確認する。
- [ステージ定義](../../src/zombie_escape/stage_constants.py) と[タイトルの解放条件](../../src/zombie_escape/screens/title.py)を参照。2ページ目以降は原則として直前のページで5面クリアが必要。
- [描画設計](../design/rendering.md)と[開発環境・テスト手順](README.md)も参照。全体マップと画像書き出しは従来の俯瞰表示を維持。

## 初回描画の再確認

リポジトリ直下で次を実行する。開発環境のセットアップ済みで、霧のキャッシュを読み込めることが前提。ロード画面と開始時のフェードを省き、各面で初期化と描画が例外なく完了するかを確認する。画面の見た目は別途 `uv run zombie-escape` で確認する。

```bash
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy PYTHONPATH=src .venv/bin/python - <<'PY'
from copy import deepcopy
import pygame

pygame.init()
screen = pygame.display.set_mode((400, 300))
from zombie_escape.config import DEFAULT_CONFIG
from zombie_escape.render import draw
from zombie_escape.render_constants import build_render_assets
from zombie_escape.screens.gameplay import GameplayScreenRunner
from zombie_escape.stage_constants import STAGES

failed = []
for stage in STAGES:
    try:
        assets = build_render_assets(stage.cell_size)
        runner = GameplayScreenRunner(
            screen=screen, clock=pygame.time.Clock(), config=deepcopy(DEFAULT_CONFIG),
            fps=60, stage=stage, show_pause_overlay=False, seed=42, render_assets=assets,
        )
        runner._show_loading_still = lambda *args, **kwargs: None
        if runner._setup_game() is not None:
            raise RuntimeError("Stage setup returned a screen transition")
        game = runner.game_data
        game.state.fade_in_started_at_ms = None
        game.state.timed_message = None
        game.camera.update(game.player)
        draw(assets, screen, game, config=runner.config)
        kinds = {getattr(getattr(e, "kind", None), "value", type(e).__name__)
                 for e in game.groups.all_sprites}
        print(stage.id, "OK", sorted(kinds))
    except Exception as exc:
        failed.append(stage.id)
        print(stage.id, "ERROR", repr(exc))
pygame.quit()
raise SystemExit(bool(failed))
PY
```
