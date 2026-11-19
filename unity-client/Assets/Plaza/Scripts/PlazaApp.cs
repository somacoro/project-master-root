using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;

namespace Plaza
{
    /// <summary>
    /// MVP の操作画面（研究者用の暫定 IMGUI）。
    /// 確定配置の GameObject はプレビュー中に動かさず、変更対象のゴーストだけを表示する。
    /// 採用は Python の確定応答を受けてから反映し、却下はゴーストを破棄して確定表示に戻す。
    /// </summary>
    public class PlazaApp : MonoBehaviour
    {
        public string serverUrl = "http://127.0.0.1:8765";
        public Camera viewCamera;
        public PlazaViewController view;
        public Color selectedColor = new Color(1f, 0.85f, 0.1f);
        public Color ghostColor = new Color(0.2f, 0.9f, 1f);

        PlazaApiClient api;
        string sessionId;
        int committedRevision = -1;
        string selectedId;
        string utterance = "少し右へ動かして";
        string status = "未接続。Python サーバを起動して「セッション開始」を押してください。";
        bool busy;
        ProposalDto pending;
        readonly List<GameObject> ghosts = new List<GameObject>();
        readonly Dictionary<Renderer, Color> originalColors = new Dictionary<Renderer, Color>();
        Rect panelRect = new Rect(10, 10, 380, 650);
        ResearchViewDto research;
        string learnerChoice = "explicit_retained_delta";
        bool showResearch = true;
        Vector2 researchScroll;
        static readonly string[] LearnerIds = { "no_update", "no_separation", "explicit_retained_delta" };
        static readonly string[] LearnerLabels = { "学習なし", "分離なし", "明示のみ" };
        static readonly string[] DemoUtterances =
        {
            "木陰が好き", "このベンチを木へ近づけて", "このベンチを動かして",
            "少し右へ動かして", "少し左へ動かして", "露店へ近づけて",
        };

        public enum Phase { Idle, Preview }
        Phase phase = Phase.Idle;

        // 自動確認（PlayModeテスト）用の読み取り口。UI操作と同じメソッドを呼ぶ
        public bool Busy => busy;
        public Phase CurrentPhase => phase;
        public string SessionId => sessionId;
        public int CommittedRevision => committedRevision;
        public string StatusText => status;
        public int GhostCount => ghosts.Count;
        public string Utterance { get => utterance; set => utterance = value; }
        public ResearchViewDto Research => research;
        /// <summary>次の「セッション開始」で使う学習方式。セッション途中では切り替えない（同じ記録の比較は影の学習器と再生で行う）。</summary>
        public string LearnerChoice { get => learnerChoice; set => learnerChoice = value; }
        public string LastResponseStatus { get; private set; }
        public string LastErrorCode { get; private set; }

        /// <summary>失敗・確認の分類（未対応／対象解決失敗／実行不能などを区別して表示）。</summary>
        public static string Category(string code)
        {
            switch (code)
            {
                case "unsupported_operation": return "未対応の操作";
                case "unsupported_reference": return "未対応の参照物";
                case "reference_missing": return "参照物の指定なし";
                case "target_unresolved": return "対象を特定できない（選択またはID指定が必要）";
                case "target_not_found": return "対象解決失敗（存在しないID）";
                case "reference_not_found": return "対象解決失敗（参照物がシーンに無い）";
                case "infeasible": return "実行不能（幾何制約）";
                case "stale_revision": return "古い版";
                case "provider_error": return "解釈器エラー";
                default: return code ?? "不明";
            }
        }
        public void SetServerUrl(string url) { serverUrl = url; api = new PlazaApiClient(url); }

        void Start()
        {
            api = new PlazaApiClient(serverUrl);
            if (viewCamera == null) viewCamera = Camera.main;
            // 既存シーンを作り直さずに使えるよう、無ければ実行時に付与する
            if (view == null && viewCamera != null)
            {
                view = viewCamera.GetComponent<PlazaViewController>();
                if (view == null)
                {
                    view = viewCamera.gameObject.AddComponent<PlazaViewController>();
                    view.targetCamera = viewCamera;
                }
            }
        }

        // ---------- 選択
        void Update()
        {
            var mouse = Mouse.current;
            if (mouse == null || !mouse.leftButton.wasPressedThisFrame || viewCamera == null) return;
            Vector2 mp = mouse.position.ReadValue();
            var guiPoint = new Vector2(mp.x, Screen.height - mp.y);
            if (panelRect.Contains(guiPoint)) return;
            PickAt(mp);
        }

        /// <summary>画面座標（左下原点）から選択する。現在の視点のカメラでレイを飛ばす。</summary>
        public string PickAt(Vector2 screenPos)
        {
            if (Physics.Raycast(viewCamera.ScreenPointToRay(screenPos), out var hit, 200f))
            {
                var po = hit.collider.GetComponentInParent<PlazaObject>();
                Select(po != null ? po.objectId : null);
            }
            else Select(null);
            return selectedId;
        }

        public string SelectedId => selectedId;

        public void Select(string id)
        {
            foreach (var kv in originalColors) if (kv.Key != null) kv.Key.material.color = kv.Value;
            originalColors.Clear();
            selectedId = id;
            if (id == null) return;
            if (PlazaSceneIO.FindObjects().TryGetValue(id, out var po))
                foreach (var r in po.GetComponentsInChildren<Renderer>())
                {
                    originalColors[r] = r.material.color;
                    r.material.color = selectedColor;
                }
        }

        // ---------- サーバ操作
        public void StartSession()
        {
            ClearPreview();
            var scene = PlazaSceneIO.Collect();
            var req = new CreateSessionRequest { scene = scene, learner_id = learnerChoice };
            Run<CreateSessionResponse>("POST", "/sessions", req, (r, err) =>
            {
                if (Failed(err, r?.status, r?.error)) return;
                sessionId = r.session_id;
                committedRevision = r.scene.scene_revision;
                research = r.research;
                PlazaSceneIO.Apply(r.scene);
                status = $"セッション開始: {sessionId}（{learnerChoice}、物体 {r.scene.objects.Length} 個を送信）";
            });
        }

        public void ProposeUtterance()
        {
            var req = new ProposeRequest
            {
                request_id = PlazaApiClient.NewRequestId(),
                base_scene_revision = committedRevision,
                utterance = utterance,
                selected_ids = selectedId != null ? new[] { selectedId } : new string[0],
            };
            Propose(req);
        }

        public void ProposeStructured(float dx, float dz)
        {
            if (selectedId == null) { status = "先に物体をクリックで選択してください"; return; }
            var req = new ProposeStructuredRequest
            {
                request_id = PlazaApiClient.NewRequestId(),
                base_scene_revision = committedRevision,
                selected_ids = new[] { selectedId },
                intent = new MoveIntentDto
                {
                    resolved_target_ids = new[] { selectedId },
                    delta_m = new Vec3Dto { x = dx, z = dz },
                },
            };
            Propose(req);
        }

        void Propose(object req)
        {
            ClearPreview();
            Run<ProposeResponse>("POST", $"/sessions/{sessionId}/proposals", req, (r, err) =>
            {
                if (err != null) { status = "エラー: " + err; return; }
                LastResponseStatus = r.status;
                LastErrorCode = r.error?.code;
                if (r.research != null && r.research.features != null && r.research.features.Length > 0) research = r.research;
                var notes = (r.interpretation_notes != null && r.interpretation_notes.Length > 0)
                    ? "\n" + string.Join("\n", r.interpretation_notes) : "";
                if (r.status == "knowledge_recorded") { status = r.message + notes; return; }
                if (r.status == "clarification_required")
                {
                    status = $"確認が必要［{Category(r.error?.code)}］{r.message}{notes}";
                    return;
                }
                if (r.status != "proposed")
                {
                    status = $"提案できません［{Category(r.error?.code)}］{r.error?.message}（確定状態・重みは不変）{notes}";
                    return;
                }
                pending = r.proposal;
                ShowPreview(pending);
                phase = Phase.Preview;
                status = "プレビュー中: " + pending.description + notes;
            });
        }

        public void SendFeedback(string decision)
        {
            if (pending == null) return;
            var req = new FeedbackRequest
            {
                request_id = PlazaApiClient.NewRequestId(),
                proposal_id = pending.proposal_id,
                decision = decision,
            };
            Run<FeedbackResponse>("POST", $"/sessions/{sessionId}/feedback", req, (r, err) =>
            {
                if (Failed(err, r?.status, r?.error))
                {
                    // 失敗時は確定表示を保持し、プレビューは残す（再試行可能）
                    return;
                }
                ClearPreview();
                PlazaSceneIO.Apply(r.scene);   // 却下時は確定配置（不変）を再描画するだけ
                committedRevision = r.scene_revision;
                if (r.research != null) research = r.research;
                status = decision == "accept"
                    ? $"採用しました。確定版 r{committedRevision} を保存済み{(r.duplicate ? "（再送: 二重更新なし）" : "")}。重みの変化は研究者パネル参照"
                    : $"却下しました。確定配置 r{committedRevision} のままです";
            });
        }

        public void Resync()
        {
            ClearPreview();
            Run<StateResponse>("GET", $"/sessions/{sessionId}/state", null, (r, err) =>
            {
                if (Failed(err, r?.status, r?.error)) return;
                committedRevision = r.scene.scene_revision;
                if (r.research != null) research = r.research;
                int n = PlazaSceneIO.Apply(r.scene);
                status = $"確定状態 r{committedRevision} を再読込（{n} 個反映）";
            });
        }

        bool Failed(string err, string st, ErrorDto e)
        {
            if (err != null) { status = "エラー: " + err; return true; }
            if (st != "ok") { status = $"失敗 [{e?.code}] {e?.message}（確定状態・重みは不変）"; return true; }
            return false;
        }

        void Run<T>(string method, string path, object body, System.Action<T, string> done)
        {
            if (busy) return;   // 処理中の重複送信を抑止
            busy = true;
            status = "通信中…";
            StartCoroutine(api.Send<T>(method, path, body, (r, e) => { busy = false; done(r, e); }));
        }

        // ---------- プレビュー表示
        void ShowPreview(ProposalDto p)
        {
            var map = PlazaSceneIO.FindObjects();
            foreach (var id in p.changed_object_ids)
            {
                if (!map.TryGetValue(id, out var src)) continue;
                ObjectDto o = null;
                foreach (var so in p.scene.objects) if (so.object_id == id) o = so;
                if (o == null) continue;
                var g = Instantiate(src.gameObject);
                g.name = "Preview_" + id;
                Destroy(g.GetComponent<PlazaObject>());
                foreach (var c in g.GetComponentsInChildren<Collider>()) Destroy(c);
                foreach (var r in g.GetComponentsInChildren<Renderer>()) r.material.color = ghostColor;
                PlazaSceneIO.PlaceTransform(g.transform, o);
                g.transform.position += Vector3.up * 0.02f;
                ghosts.Add(g);
            }
        }

        void ClearPreview()
        {
            foreach (var g in ghosts) if (g != null) Destroy(g);
            ghosts.Clear();
            pending = null;
            phase = Phase.Idle;
        }

        // ---------- 画面
        void OnGUI()
        {
            GUILayout.BeginArea(panelRect, GUI.skin.box);
            GUILayout.Label($"<b>都市広場編集 MVP</b>  解釈: {research?.interpreter_id ?? "-"}（LLM未接続）", Rich());
            GUILayout.BeginHorizontal();
            GUILayout.Label("Server", GUILayout.Width(50));
            serverUrl = GUILayout.TextField(serverUrl);
            GUILayout.EndHorizontal();
            GUILayout.Label($"Session: {sessionId ?? "-"}   確定版: r{(committedRevision < 0 ? "-" : committedRevision.ToString())}");
            GUILayout.Label($"選択中: {selectedId ?? "（クリックで選択）"}   状態: {(busy ? "処理中" : phase.ToString())}");
            if (view != null)
            {
                // 視点切替は処理中・プレビュー中も可（表示のみで確定状態に影響しない）
                GUILayout.BeginHorizontal();
                GUILayout.Label("視点", GUILayout.Width(30));
                bool top = view.Mode == PlazaViewController.ViewMode.TopDown;
                if (GUILayout.Toggle(top, "俯瞰", GUI.skin.button) && !top) view.SetMode(PlazaViewController.ViewMode.TopDown);
                if (GUILayout.Toggle(!top, "斜め3D", GUI.skin.button) && top) view.SetMode(PlazaViewController.ViewMode.Oblique);
                GUILayout.EndHorizontal();
            }

            GUI.enabled = !busy;
            if (research != null && sessionId != null)
                GUILayout.Label($"<b>このセッションの学習方式: {LabelOf(research.active_learner_id)}</b>（候補選択に使用中。途中変更不可）", Rich());
            GUILayout.BeginHorizontal();
            GUILayout.Label("次に開始するセッション", GUILayout.Width(120));
            for (int i = 0; i < LearnerIds.Length; i++)
                if (GUILayout.Toggle(learnerChoice == LearnerIds[i], LearnerLabels[i], GUI.skin.button))
                    learnerChoice = LearnerIds[i];
            GUILayout.EndHorizontal();
            if (GUILayout.Button("セッション開始（Unityのシーンを送信）"))
            {
                api = new PlazaApiClient(serverUrl);
                StartSession();
            }

            bool hasSession = sessionId != null;
            GUI.enabled = !busy && hasSession && phase == Phase.Idle;
            GUILayout.Label("発話（好み・配置評価・編集指示。限定規則のモック。LLM未接続）");
            utterance = GUILayout.TextField(utterance);
            if (GUILayout.Button("送信（好みの記録 または 提案の作成）")) ProposeUtterance();
            GUILayout.BeginHorizontal();
            for (int i = 0; i < 3; i++) if (GUILayout.Button(DemoUtterances[i], Small())) utterance = DemoUtterances[i];
            GUILayout.EndHorizontal();
            GUILayout.BeginHorizontal();
            for (int i = 3; i < DemoUtterances.Length; i++) if (GUILayout.Button(DemoUtterances[i], Small())) utterance = DemoUtterances[i];
            GUILayout.EndHorizontal();
            GUILayout.Label("構造化移動指示（選択物体、モック）");
            GUILayout.BeginHorizontal();
            if (GUILayout.Button("+x 2m")) ProposeStructured(2, 0);
            if (GUILayout.Button("-x 2m")) ProposeStructured(-2, 0);
            if (GUILayout.Button("+z 2m")) ProposeStructured(0, 2);
            if (GUILayout.Button("-z 2m")) ProposeStructured(0, -2);
            GUILayout.EndHorizontal();

            GUI.enabled = !busy && phase == Phase.Preview;
            GUILayout.BeginHorizontal();
            if (GUILayout.Button("採用", GUILayout.Height(30))) SendFeedback("accept");
            if (GUILayout.Button("却下", GUILayout.Height(30))) SendFeedback("reject");
            GUILayout.EndHorizontal();

            GUI.enabled = !busy && hasSession;
            if (GUILayout.Button("確定状態を再読込（Pythonから）")) Resync();
            GUI.enabled = true;
            showResearch = GUILayout.Toggle(showResearch, "研究者パネルを表示（特徴・重み・根拠）");

            GUILayout.Space(6);
            GUILayout.Label(status, Wrap());
            GUILayout.EndArea();

            // 方位表示。両視点とも南から北向きなので 右=+x、奥(画面上/前方)=+z
            var s = new GUIStyle(GUI.skin.label) { fontSize = 16, alignment = TextAnchor.MiddleCenter };
            bool obl = view != null && view.Mode == PlazaViewController.ViewMode.Oblique;
            GUI.Label(new Rect(Screen.width - 150, 10, 140, 24), obl ? "斜め3D（南から）" : "俯瞰", s);
            GUI.Label(new Rect(Screen.width - 150, 34, 140, 24), "↑ 奥 (+z)", s);
            GUI.Label(new Rect(Screen.width - 150, 58, 140, 24), "→ 右 (+x)", s);

            if (showResearch && research != null) DrawResearchPanel();
        }

        void DrawResearchPanel()
        {
            float w = 430f;
            var rect = new Rect(Screen.width - w - 10, 90, w, Mathf.Max(200, Screen.height - 100));
            GUILayout.BeginArea(rect, GUI.skin.box);
            researchScroll = GUILayout.BeginScrollView(researchScroll);
            var rich = Rich();
            GUILayout.Label($"<b>研究者パネル</b>  方式: <b>{research.active_learner_id}</b>  episode: {research.episode_id}", rich);
            GUILayout.Label($"{research.feature_set_version} / {research.config_version}", Small());

            GUILayout.Label("<b>特徴値</b>（確定 → プレビュー）", rich);
            foreach (var f in research.features)
                GUILayout.Label(f.has_proposal
                    ? $"  {f.name}: {f.committed:0.000} → {f.proposal:0.000} ({f.proposal - f.committed:+0.000;-0.000})"
                    : $"  {f.name}: {f.committed:0.000}", rich);

            GUILayout.Label($"<b>使用中の重み（候補選択に使用）: {LabelOf(research.active_learner_id)}</b>", rich);
            if (research.active_weights != null)
                foreach (var wr in research.active_weights)
                    GUILayout.Label($"  <b>{wr.name}: {wr.value:+0.0000;-0.0000}</b>", rich);
            GUILayout.Label("<color=#9a9a9a>比較専用（同じ採用記録で計算。候補選択には使わない）</color>", rich);
            foreach (var l in research.learners)
            {
                if (l.active) continue;
                var sb = new System.Text.StringBuilder();
                foreach (var wr in l.weights) sb.Append($"{wr.name} {wr.value:+0.0000;-0.0000}  ");
                GUILayout.Label($"<color=#9a9a9a>  {LabelOf(l.learner_id)} 更新{l.update_count}回: {sb}</color>", Small(true));
            }

            GUILayout.Label($"<b>学習根拠</b>（{research.evidence.Length}件）", rich);
            foreach (var e in research.evidence)
            {
                var sign = e.polarity > 0 ? "+" : e.polarity < 0 ? "-" : "0";
                var sup = e.supported ? "" : " [未実装特徴]";
                GUILayout.Label($"  {e.evidence_id} {e.feature_id}{sign} {e.scope} {e.status} {e.episode_id}{sup}\n     「{e.source_span}」", Small());
            }

            if (research.audit_lines != null && research.audit_lines.Length > 0)
            {
                GUILayout.Label("<b>直近の学習（使用中の方式）・提案</b>  根拠ごとの判定と理由", rich);
                foreach (var line in research.audit_lines) GUILayout.Label(line, Small());
            }
            GUILayout.EndScrollView();
            GUILayout.EndArea();
        }

        static GUIStyle Rich() => new GUIStyle(GUI.skin.label) { richText = true };
        static GUIStyle Wrap() => new GUIStyle(GUI.skin.label) { wordWrap = true };
        static string LabelOf(string learnerId)
        {
            int i = System.Array.IndexOf(LearnerIds, learnerId);
            return i >= 0 ? $"{LearnerLabels[i]}（{learnerId}）" : learnerId;
        }

        static GUIStyle Small(bool rich = false) => new GUIStyle(GUI.skin.label) { fontSize = 11, wordWrap = true, richText = rich };
    }
}
