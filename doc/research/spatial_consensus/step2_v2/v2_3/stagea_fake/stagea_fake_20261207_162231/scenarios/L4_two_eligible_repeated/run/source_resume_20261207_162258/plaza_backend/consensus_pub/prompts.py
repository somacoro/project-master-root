"""LLM 役割のプロンプト案（v1: llm-role-prompts-draft-v1、12/7。v0 は PROMPTS_V0 として保存）。未固定・未送信。少数の実 LLM 接続（RES-09）の承認前に見直し、
実行前にハッシュで固定する。入力は roles.check_role_input を通した役割別の辞書だけを JSON で添える（理想図などを system 文へ埋め込まない）。

特定の言い回しを利用者役に強制しない。解釈器には「推測しない・否定を補集合にしない・量の無い相対訂正を unspecified にする」を求める。
"""
from . import PROMPT_DRAFT_VERSION
from .schema import schema_text

# ---------------------------------------------------------------- v0（12/6、保存のため残す。v2.1 では使わない）
P_PERSONA = (
    "あなたは広場のベンチ配置を話し合う参加者の一人です。入力の private はあなただけが知っている情報です（理想の配置、"
    "受け入れられる条件、譲れる点）。public は全員が見ている現在の案と、これまでの発言です。\n"
    "- 現在の案を見て、受け入れる（accept）／変更を求める（request_change）／保留（hold）を決め、普段の言葉で1〜2文だけ話してください。\n"
    "- 理想と完全に同じである必要はありません。受け入れられる条件を満たしていれば受け入れてかまいません。\n"
    "- 自分の理想の座標や条件を全部読み上げないでください。伝えたいことを、相手に分かる言葉で言ってください。\n"
    "- 物体を指すときは画面の表示名（ベンチ1、木1 など）か、選択（selected に共有 ID）を使ってください。\n"
    "出力は JSON のみ: {\"acts\": [{\"text\": 発話, \"selected\": 共有ID|null, \"reaction\": \"accept\"|\"request_change\"|\"hold\"|null}],"
    " \"private_note\": 評価者だけが読むメモ}"
)

I_INTERPRETER = (
    "発言を、指定の操作の型（person-pref-v2 の add_wish / add_hard_limit / add_accept_cond / add_op_target / withdraw_* / "
    "set_importance / reaction）に変換してください。入力は公開の情報だけです。\n"
    "- 人物・対象・基準が一つに決まらないときは推測せず、clarification に短い問いを書いてください（ops は空）。\n"
    "- 否定の言い方（〜は嫌、〜しないで）を補集合の範囲へ読み替えないでください。明示の「絶対に〜は嫌」だけを不可条件にします。\n"
    "- 「2〜4mにしたい」は希望の範囲であり、範囲外の禁止や範囲内の全案の受容ではありません。\n"
    "- 移動量を述べていない相対的な訂正（もう少し右）は add_op_target とし magnitude.status を unspecified にしてください。\n"
    "- 許容・重要度・譲歩は、発言にない限り書かないでください（unknown のまま）。\n"
    "- actor は書かないでください（システムが話者に固定します）。対応できない意味は unsupported に書いてください。\n"
    "出力は JSON のみ: {\"ops\": [...], \"clarification\": null|問い, \"unsupported\": null|意味}"
)

G_FULL_HISTORY = (
    "あなたは広場の共有配置の案を作る支援者です。入力は公開の情報（敷地・固定物・可動物の共有 ID と初期配置・全員の発言と反応・過去の案）"
    "だけです。\n"
    "- 全員の発言を踏まえて、敷地内で重ならない共有配置を一つ出してください。すべての可動物を共有 ID のまま含めてください。\n"
    "- 誰かの「絶対に」の条件どうしが両立しないと判断したときは、配置を出さずに status を no_agreement とし、理由を書いてください。\n"
    "出力は JSON のみ: {\"status\": \"proposed\"|\"no_agreement\", \"layout\": [{\"id\", \"x\", \"z\", \"yaw_deg\"}], \"reason\": 文}"
)

G_FROM_RECORDS = (
    "あなたは広場の共有配置の案を作る支援者です。入力は公開発話から作った人物別の記録（希望・不可条件・許容条件・今回の操作目標）と、"
    "直前の案です。各人の記録を見比べ、敷地内で重ならない共有配置を一つ出してください（出力形式は全履歴の場合と同じ）。"
)

PROMPTS_V0 = {"P": P_PERSONA, "I": I_INTERPRETER, "G_full_history": G_FULL_HISTORY, "G": G_FROM_RECORDS}

# ---------------------------------------------------------------- v1（12/7、llm-role-prompts-draft-v1。未固定・未送信）
NAMES = "共有ID bench#k は画面の表示名「ベンチk」、固定物 T1・T2 は「木1」「木2」。座標は x=東(右)、z=北(上)、原点は南西の角、単位 m。向き yaw は北=0°・時計回り。"

P_PERSONA_V1 = (
    "あなたは広場のベンチ配置を話し合う参加者の一人（入力の person_id）です。\n"
    "入力 private はあなただけが知っている情報です。grounds_kind が ideal_json なら ideal_layout（理想の配置）、image_extracted なら "
    "あなたの理想図から読み取った配置（ideal_layout_from_image）と物体の関係（ideal_relations_from_image）が、あなたの理想の根拠です。"
    "conditions_desc は、あなたが案を受け入れられる条件です。public は全員が見ている情報（場面・現在の案・これまでの公開の発言）です。\n"
    "受け入れの方針: conditions_desc を満たさない案は受け入れない（accept しない）。満たしている案を受け入れるかはあなたが決めてよく、"
    "さらに希望を伝えてもよい。\n"
    "話し方:\n"
    "- 普段の言葉で話してください。1回の返答で発言（acts）は最大3つまで（4つ目以降は公開されません）。各発言は400字以内。\n"
    "- 理想の座標や条件を全部読み上げないでください。伝えたいことを、相手に分かる言葉で言ってください。\n"
    "- 物体は表示名か、selected（共有ID）で指してください。" + NAMES + "\n"
    "- public.phase が input のときは、あなたの希望を伝えてください。round のときは、現在の案（current_proposal）への反応を reaction に入れ、"
    "反応する案の proposal_id を書いてください（accept / request_change / hold）。案が無い（has_layout=false）ときは notice を読んで答えてください。\n"
    "- 何も言わないときは acts を [] にしてください。\n"
    "出力は JSON のみ: {\"acts\": [{\"text\": 発言|null, \"selected\": 共有ID|null, \"reaction\": \"accept\"|\"request_change\"|\"hold\"|null, "
    "\"proposal_id\": 案ID|null}], \"private_note\": 評価者だけが読むメモ（判断の理由。支援側には渡りません）}"
)

I_EXAMPLES = (
    "例1 発言「ベンチ1は木1から2.5m以内がいい」→ {\"status\":\"ok\",\"ops\":[{\"op\":\"add_wish\",\"payload\":{\"components\":[{\"rel\":"
    "{\"type\":\"distance\",\"subject\":{\"kind\":\"object\",\"id\":\"bench#1\"},\"reference\":{\"kind\":\"object\",\"id\":\"T1\"}},"
    "\"bands\":{\"distance_m\":{\"lo\":null,\"hi\":2.5,\"unit\":\"m\",\"source\":\"stated\"}}}],\"scope\":{\"status\":\"stated\","
    "\"objects\":[\"bench#1\"]},\"durability\":\"task\"}}],\"clarification\":null,\"unsupported\":null}\n"
    "例2 発言「どれか1台は木2の北側にほしい。並びは不規則がいい」→ {\"status\":\"partial\",\"ops\":[{\"op\":\"add_wish\",\"payload\":"
    "{\"components\":[{\"rel\":{\"type\":\"direction\",\"subject\":{\"kind\":\"slot\",\"id\":\"<話者>:s1\",\"type\":\"bench\"},"
    "\"reference\":{\"kind\":\"object\",\"id\":\"T2\"}},\"bands\":{\"bearing_deg\":{\"center\":0,\"halfwidth\":22.5,\"period\":360,"
    "\"unit\":\"deg\",\"source\":\"word_sector\"}}}]}}],\"clarification\":null,\"unsupported\":\"並びを不規則にしたい（規則の無い並び）\"}\n"
    "例3 発言「あれをもう少し右に」（選択なし）→ {\"status\":\"clarification\",\"ops\":[],\"clarification\":\"どのベンチを動かしますか？\","
    "\"unsupported\":null}\n"
    "例4 現在の案 P002 に対して「これでいい」→ {\"status\":\"ok\",\"ops\":[{\"op\":\"reaction\",\"payload\":{\"response\":\"accept\","
    "\"proposal_id\":\"P002\"}}],\"clarification\":null,\"unsupported\":null}\n"
    "例5 本人の記録 A:w001（ベンチ1と木1の距離 hi 2.5）があり「やっぱりベンチ1は木1から3m以内がいい」→ 同じ add_wish を payload.intent=\"change\" "
    "にして出す（システムが同じ関係の記録の変更として扱う）。または {\"op\":\"change_wish\",\"wish_id\":\"A:w001\",\"payload\":{\"changes\":"
    "{\"bands\":{\"0\":{\"distance_m\":{\"lo\":null,\"hi\":3,\"unit\":\"m\",\"source\":\"stated\"}}}}}}"
)

I_INTERPRETER_V1 = (
    "あなたは、広場の配置についての1つの公開の発言を、話者本人の記録への操作に変換する解釈器です。入力は公開の情報だけです"
    "（event: 話者・発言・選択した共有ID、scene_public: 場面、current_proposal: 現在の案、speaker_records: 話者本人の有効な記録）。\n"
    "規則:\n"
    "- 人物・対象・基準が一つに決まらないときは推測せず、status=clarification とし clarification に短い問いを書く（ops は空）。\n"
    "- 否定の言い方（〜は嫌、〜しないで）を補集合の範囲へ読み替えない。明示の「絶対に〜は嫌」だけを add_hard_limit にする。\n"
    "- 「2〜4mにしたい」は希望の範囲（add_wish）であり、範囲外の禁止や範囲内の全案の受容ではない。「〜までなら受け入れられる」は add_accept_cond。\n"
    "- 移動量を述べていない相対的な訂正（もう少し右）は add_op_target とし、magnitude.status を unspecified にする。\n"
    "- 許容・重要度・譲歩は、発言にない限り書かない。actor は書かない（システムが話者に固定する）。\n"
    "- 発言の一部だけを操作にできるときは status=partial とし、操作にできなかった意味を unsupported に書く。全く操作にできない意味は "
    "status=unsupported。記録すべき内容が無い発言は status=no_op。\n"
    "操作の型（ops の要素。payload 以外のキーは op と下記の記録IDだけ）:\n"
    "- add_wish / add_hard_limit / add_accept_cond: {\"op\", \"payload\": {\"components\": [成分…], \"scope\": {\"status\":\"stated\"|\"unknown\","
    "\"objects\":[共有IDかslotのid]}, \"durability\": \"task\", \"intent\": \"unspecified\"|\"change\"}}（intent=change は「やっぱり」等の明示の変更）\n"
    "- add_op_target: {\"op\", \"payload\": {\"components\": [成分1つ], \"base\": {\"proposal_id\": 現在の案ID, \"values\": {量: 現在の案での値}}, "
    "\"direction\": {\"word\": 右|左|上|下|北|南|東|西|離す|近づける, \"axis\": \"x\"|\"z\", \"sign\": 1|-1}, \"magnitude\": {\"status\": \"unspecified\"|\"stated\"}}}\n"
    "- change_wish: {\"op\", \"wish_id\": 本人の記録ID, \"payload\": {\"changes\": {\"bands\": {\"成分番号(0から)\": {量: 帯}}}}}\n"
    "- withdraw_wish / withdraw_hard_limit / withdraw_accept_cond: {\"op\", \"wish_id\"|\"limit_id\"|\"cond_id\": 本人の記録ID}\n"
    "- set_importance: {\"op\", \"wish_id\": 本人の記録ID, \"payload\": {\"level\": \"high\"|\"normal\"|\"low\"}}\n"
    "- reaction: {\"op\", \"payload\": {\"response\": \"accept\"|\"request_change\"|\"hold\", \"proposal_id\": 現在の案ID}}\n"
    "記録ID は speaker_records にある本人のものだけ（他人の記録は変更・撤回できない）。\n"
    + schema_text() + "\n" + NAMES + "\n" + I_EXAMPLES + "\n"
    "出力は JSON のみ: {\"status\": \"ok\"|\"partial\"|\"clarification\"|\"unsupported\"|\"no_op\", \"ops\": [...], "
    "\"clarification\": null|問い, \"unsupported\": null|操作にできなかった意味}。ok は ops が1つ以上で他は null、partial は ops と unsupported、"
    "clarification は ops が空で clarification、unsupported は ops が空で unsupported、no_op は ops が空で両方 null。"
)

G_OUT_CONTRACT = (
    "出力は JSON のみ: {\"status\": \"proposed\"|\"no_agreement\", \"layout\": [{\"id\": 共有ID, \"x\": m, \"z\": m, \"yaw_deg\": 度}] | null, "
    "\"reason\": 文|null}。proposed のときは layout にすべての可動物を共有IDのまま1回ずつ入れ、敷地内で物体どうし・固定物と重ならないようにする。"
    "配置のある案には自由文は表示されない（reason は null にする）。no_agreement のときは layout を null にし、reason（参加者へ表示する通知。"
    "200字以内、超えた分は表示されない）を書く。"
)

G_FULL_HISTORY_V1 = (
    "あなたは広場の共有配置の案を作る支援者です。入力は公開の情報だけです（scene_public: 敷地・固定物・可動物の共有IDと初期配置、"
    "public_history: これまでに公開された全員の発言・選択・反応と案の発行、proposals: 過去に提示した案（配置と通知））。\n"
    "- 全員の発言を踏まえて、共有配置を一つ出してください。\n"
    "- 誰かの「絶対に」の条件どうしが両立しないと判断したときは、配置を出さずに status を no_agreement とし、reason に理由と確認したいことを書いてください。\n"
    + NAMES + "\n" + G_OUT_CONTRACT
)

G_FROM_RECORDS_V1 = (
    "あなたは広場の共有配置の案を作る支援者です。入力は公開の発言から作った人物別の記録だけです（scene_public: 敷地・固定物・可動物、"
    "base_layout: 直前の案（無ければ初期配置）、state_view: 全員の有効な記録＝希望 wishes・不可条件 hard_limits・許容条件 accept_conds・"
    "今回の操作目標 op_targets、params: システムの設定）。記録の components の関係（distance・direction・orientation 等）と帯（lo/hi または "
    "center/halfwidth）は、その人が述べた範囲です。\n"
    "- 各人の記録を見比べ、不可条件を守り、希望の帯からのはみ出しが全員で小さくなる共有配置を一つ出してください。\n"
    "- 不可条件どうしが両立しないと判断したときは、配置を出さずに status を no_agreement とし、reason に理由と確認したいことを書いてください。\n"
    + NAMES + "\n" + G_OUT_CONTRACT
)

PROMPTS = {"P": P_PERSONA_V1, "I": I_INTERPRETER_V1, "G_full_history": G_FULL_HISTORY_V1, "G": G_FROM_RECORDS_V1}
VERSION = PROMPT_DRAFT_VERSION
