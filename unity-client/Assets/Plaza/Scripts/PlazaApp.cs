using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;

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
        Rect panelRect = new Rect(10, 10, 420, 760);
        ResearchViewDto research;
        string learnerChoice = "explicit_retained_delta";
        bool showResearch = true;
        Vector2 researchScroll;
        static readonly string[] LearnerIds = { "no_update", "no_separation", "explicit_retained_delta", "explicit_net_delta", "explicit_direct_state" };
        static readonly string[] LearnerLabels = { "学習なし", "分離なし", "明示のみ", "明示・正味(案A)", "明示・直接(比較用)" };
        static readonly string[] ConditionIds = { "no_preference", "history_llm", "explicit_state", "distance_S" };
        static readonly string[] ConditionLabels = { "好み利用なし", "履歴LLM", "明示的選好状態", "距離の受容証拠" };
        string conditionChoice = "explicit_state";
        bool participantMode;
        string participantId = "";
        string taskId = "";
        string conditionCode = "";
        ProposalDto lastProposal;
        PilotTaskResponse task;
        bool showPhrases;
        public PilotTaskResponse Task => task;

        /// <summary>シーン再読込後に新規セッションを開始するための引継ぎ（条件間で配置・学習状態・履歴をリセット）。</summary>
        class StartRequest { public string condition, learner, participant, task, code, server; public bool participantMode; public int timeout; }
        static StartRequest pendingStart;
        static readonly string[] DemoUtterances =
        {
            "木陰が好き", "このベンチを木へ近づけて", "このベンチを動かして",
            "このベンチをいい感じに配置して", "もう少し木から離して", "この案は近すぎる", "やっぱりやめて",
        };

        /// <summary>Unknown: 応答が得られず、サーバの状態が分からない。Aborted: 技術的失敗として中止した試行。</summary>
        public enum Phase { Idle, Preview, Unknown, Aborted }
        Phase phase = Phase.Idle;
        const int MaxRecoverAttempts = 3;
        System.Action outstanding;      // 答えの得られていない操作を、同じ request_id で再送する
        string outstandingId;
        int recoverAttempts;
        int requestTimeoutSeconds = 90;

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
        public string ConditionChoice { get => conditionChoice; set => conditionChoice = value; }
        public bool ParticipantMode { get => participantMode; set => participantMode = value; }
        public bool ResearchPanelVisible => showResearch && !participantMode && research != null;
        public ProposalDto LastProposal => lastProposal;
        /// <summary>発話を送れるか。プレビュー中も、直前の案への訂正・撤回・好みの発話のために送れる。</summary>
        public bool CanSendUtterance => !busy && sessionId != null && (phase == Phase.Idle || phase == Phase.Preview);
        /// <summary>課題を終了できるか（提示中の案があるときは先に採用・却下・撤回する）。</summary>
        public bool CanEndTask => !busy && sessionId != null && phase == Phase.Idle;
        public bool CanFeedback => !busy && phase == Phase.Preview && pending != null;
        public bool CanRecover => !busy && phase == Phase.Unknown;
        /// <summary>状態不明のまま別の試行へ進ませない（確認するか、中止してから）。</summary>
        public bool CanStartNew => !busy && phase != Phase.Unknown;
        public string OutstandingRequestId => outstandingId;
        /// <summary>通信待ちの秒数（テストでは短くする）。</summary>
        public int RequestTimeoutSeconds
        {
            get => requestTimeoutSeconds;
            set { requestTimeoutSeconds = value; if (api != null) api.timeoutSeconds = value; }
        }

        /// <summary>初期配置（シーン）を読み直し、指定条件で新規セッションを開始する。</summary>
        public void ResetAndStart(string condition, string learner, bool participant = false,
                                  string participantIdArg = "", string taskIdArg = "", string code = "")
        {
            pendingStart = new StartRequest { condition = condition, learner = learner, participant = participantIdArg,
                                              task = taskIdArg, code = code, server = serverUrl, participantMode = participant,
                                              timeout = requestTimeoutSeconds };
            SceneManager.LoadScene(SceneManager.GetActiveScene().name);
        }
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
                case "infeasible": return "条件を満たす案なし";
                case "stale_revision": return "古い版";
                case "pending_proposal": return "提示中の案がある（先に採用・却下・撤回）";
                case "retract_scope_ambiguous": return "取り消す範囲の確認";
                case "reference_ambiguous": return "基準にする物体の確認";
                case "provider_error": return "解釈器エラー";
                default: return code ?? "不明";
            }
        }
        public void SetServerUrl(string url) { serverUrl = url; MakeApi(); }
        void MakeApi() { api = new PlazaApiClient(serverUrl) { timeoutSeconds = requestTimeoutSeconds }; }

        void Start()
        {
            if (pendingStart != null) { serverUrl = pendingStart.server; requestTimeoutSeconds = pendingStart.timeout; }
            MakeApi();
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
            if (pendingStart != null)
            {
                var p = pendingStart;
                pendingStart = null;
                conditionChoice = p.condition; learnerChoice = p.learner; participantMode = p.participantMode;
                participantId = p.participant; taskId = p.task; conditionCode = p.code;
                if (string.IsNullOrEmpty(taskId)) StartSession();
                else LoadTaskThenStart();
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
            Physics.SyncTransforms();   // 配置を動かした直後でも、見えている位置で選択できるようにする（物理の更新を待たない）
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

        /// <summary>課題の初期配置とカードを取得して適用してから開始する。失敗したら開始しない。</summary>
        void LoadTaskThenStart()
        {
            Run<PilotTaskResponse>("GET", $"/pilot/tasks/{taskId}", null, (r, err) =>
            {
                if (Failed(err, r?.status, r?.error)) { status = $"課題 {taskId} を読み込めません。開始していません。 " + status; return; }
                task = r;
                var map = PlazaSceneIO.FindObjects();
                foreach (var pos in r.positions)
                    if (map.TryGetValue(pos.object_id, out var po))
                        po.transform.position = new Vector3(pos.x, 0f, pos.z);
                StartSession();
            });
        }

        // ---------- サーバ操作
        public void StartSession()
        {
            ClearPreview();
            var scene = PlazaSceneIO.Collect();
            var req = new CreateSessionRequest
            {
                scene = scene, learner_id = learnerChoice, selection_condition = conditionChoice,
                meta = new SessionMetaDto { participant_id = participantId, task_id = taskId, condition_code = conditionCode,
                                            ui_mode = participantMode ? "participant" : "researcher" },
            };
            Run<CreateSessionResponse>("POST", "/sessions", req, (r, err) =>
            {
                if (Failed(err, r?.status, r?.error)) return;
                sessionId = r.session_id;
                committedRevision = r.scene.scene_revision;
                research = r.research;
                PlazaSceneIO.Apply(r.scene);
                status = ForMode($"セッション開始: {sessionId}（{learnerChoice}、物体 {r.scene.objects.Length} 個を送信）",
                                 "準備ができました。希望を入力してください。");
            });
        }

        public void ProposeUtterance()
        {
            if (!CanSendUtterance) return;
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
            if (busy || phase != Phase.Idle) return;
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

        /// <summary>配置課題を終了する。課題方針だけが失効し、一般的好みと確定配置は残る。</summary>
        public void EndTask()
        {
            if (!CanEndTask) { status = "課題を終了できません（提示中の案を採用・却下・撤回してください）"; return; }
            var req = new TaskResetRequest { request_id = PlazaApiClient.NewRequestId() };
            Mutate<TaskResetResponse>($"/sessions/{sessionId}/task/reset", req.request_id, req, r =>
            {
                LastResponseStatus = r.status;
                LastErrorCode = r.error?.code;
                if (Failed(null, r.status, r.error)) return;
                if (r.research != null) research = r.research;
                status = ForMode($"課題 {r.ended_task_id} を終了しました（課題方針と今回の評価だけ失効。一般的な好みと配置はそのまま）。次の課題: {r.task_id}",
                                 "ここまでの課題を終了しました。");
            });
        }

        void Propose(object req)
        {
            // 応答を受けるまでプレビューを消さない（失敗・確認・好みの記録では、サーバ側の提示中の案も残っている）
            var id = (req as ProposeRequest)?.request_id ?? (req as ProposeStructuredRequest)?.request_id
                     ?? (req as DistanceFeedbackRequest)?.request_id ?? ((ScopeAnswerRequest)req).request_id;
            Mutate<ProposeResponse>($"/sessions/{sessionId}/proposals", id, req, r =>
            {
                LastResponseStatus = r.status;
                LastErrorCode = r.error?.code;
                if (r.research != null && r.research.features != null && r.research.features.Length > 0) research = r.research;
                var notes = (r.interpretation_notes != null && r.interpretation_notes.Length > 0)
                    ? "\n" + string.Join("\n", r.interpretation_notes) : "";
                // 利用者モードの文はペルソナ対話と同じ中立文（条件・方式・特徴・根拠の判定を出さない）
                if (r.status == "knowledge_recorded") { status = ForMode(r.message + notes, "承知しました。"); return; }
                if (r.status == "withdrawn") { ClearPreview(); status = ForMode(r.message + notes, "案を取り消しました。配置は元のままです。"); return; }
                if (r.status == "clarification_required")
                {
                    status = ForMode($"確認が必要［{Category(r.error?.code)}］{r.message}{notes}", "確認させてください: " + r.message);
                    return;
                }
                if (r.status != "proposed")
                {
                    status = ForMode($"提案できません［{Category(r.error?.code)}］{r.error?.message}（確定状態・重みは不変）{notes}",
                                     r.error?.code == "infeasible" && !string.IsNullOrEmpty(r.error.message)
                                         ? r.error.message + " 配置は変わっていません。"
                                         : $"その依頼には対応できませんでした［{Category(r.error?.code)}］。配置は変わっていません。");
                    return;
                }
                ClearPreview();    // 直前提案への訂正では古いゴーストを消して新しい提案を表示
                pending = r.proposal;
                lastProposal = r.proposal;
                ShowPreview(pending);
                phase = Phase.Preview;
                var desc = participantMode && !string.IsNullOrEmpty(pending.description_neutral)
                    ? pending.description_neutral : pending.description;
                status = ForMode("プレビュー中: " + desc + notes, "案を表示しました: " + desc);
            });
        }

        static readonly Dictionary<string, string> DistanceWords = new Dictionary<string, string>
            { { "too_close", "木に近すぎる" }, { "too_far", "木から遠すぎる" }, { "acceptable", "この距離ならよい" } };

        /// <summary>提示中の案への距離の評価（ボタン）。配置・確定版は変えない（採用は別）。</summary>
        public void SendDistanceFeedback(string kind)
        {
            if (!CanFeedback) return;
            var req = new DistanceFeedbackRequest
            {
                request_id = PlazaApiClient.NewRequestId(), base_scene_revision = committedRevision,
                utterance = DistanceWords[kind], selected_ids = new string[0],
                distance_feedback = new DistanceFeedbackDto { kind = kind, proposal_id = pending.proposal_id, source_span = DistanceWords[kind], scope = new ScopeDto { kind = "" } },
            };
            Propose(req);
        }

        public bool HasDistanceQuestion => research != null && !string.IsNullOrEmpty(research.distance_question_id);

        /// <summary>範囲の確認への回答（このベンチだけ／今回のほかのベンチにも／普段の好み／答えない）。配置は変えない。</summary>
        public void AnswerDistanceScope(string answer)
        {
            if (!CanSendUtterance || !HasDistanceQuestion) return;
            var words = new Dictionary<string, string> { { "this_object", "このベンチだけ" }, { "task", "今回のほかのベンチにも" }, { "general", "普段の好み" }, { "cancel", "答えない" } };
            var req = new ScopeAnswerRequest
            {
                request_id = PlazaApiClient.NewRequestId(), base_scene_revision = committedRevision, utterance = words[answer],
                selected_ids = new string[0], scope_answer = new ScopeAnswerDto { question_id = research.distance_question_id, answer = answer },
            };
            Propose(req);
        }

        public void SendFeedback(string decision)
        {
            if (!CanFeedback) return;
            var req = new FeedbackRequest
            {
                request_id = PlazaApiClient.NewRequestId(),
                proposal_id = pending.proposal_id,
                decision = decision,
            };
            Mutate<FeedbackResponse>($"/sessions/{sessionId}/feedback", req.request_id, req, r =>
            {
                if (Failed(null, r.status, r.error)) return;      // 古い案と分かった失敗は Mutate が照合へ回す
                ClearPreview();
                PlazaSceneIO.Apply(r.scene);   // 却下時は確定配置（不変）を再描画するだけ
                committedRevision = r.scene_revision;
                if (r.research != null) research = r.research;
                status = participantMode ? (decision == "accept" ? "採用しました。" : "却下しました。配置は元のままです。") : decision == "accept"
                    ? $"採用しました。確定版 r{committedRevision} を保存済み{(r.duplicate ? "（再送: 二重更新なし）" : "")}。重みの変化は研究者パネル参照"
                    : $"却下しました。確定配置 r{committedRevision} のままです";
            });
        }

        public void Resync()
        {
            if (busy || sessionId == null || phase != Phase.Idle) return;   // 提示中の案を画面だけ消さない
            Run<StateResponse>("GET", $"/sessions/{sessionId}/state", null, (r, err) =>
            {
                if (Failed(err, r?.status, r?.error)) return;
                if (PendingIdOf(r) != null || r.aborted) { EnterUnknown("画面に無い案がサーバで提示中です"); return; }
                committedRevision = r.scene.scene_revision;
                if (r.research != null) research = r.research;
                int n = PlazaSceneIO.Apply(r.scene);
                status = $"確定状態 r{committedRevision} を再読込（{n} 個反映）";
            });
        }

        // ---------- 通信断（doc/research/scope_v4/spec_2026-11-26.md §5）
        static readonly string[] MismatchCodes = { "stale_revision", "proposal_not_found", "proposal_not_pending" };

        /// <summary>状態を変える操作。決定的な答えが得られるまで、成功とも失敗ともみなさない。</summary>
        void Mutate<T>(string path, string requestId, object body, System.Action<T> apply) where T : class, IServerReply
        {
            if (busy) return;
            bool recovering = phase == Phase.Unknown;
            outstanding = () => Mutate(path, requestId, body, apply);       // 同じ本文 = 同じ request_id
            outstandingId = requestId;
            Run<T>("POST", path, body, (r, err) =>
            {
                var code = r?.Error?.code;
                if (err != null || r == null || string.IsNullOrEmpty(r.Status) || code == "internal_error")
                {
                    EnterUnknown(err ?? "サーバ内部エラー");
                    return;
                }
                if (code == "request_result_unavailable" || code == "session_aborted") { AbortTrial(code); return; }
                outstanding = null;
                outstandingId = null;
                if (recovering) phase = pending != null ? Phase.Preview : Phase.Idle;   // 照合が済むまで下で Unknown に戻す
                apply(r);
                if (recovering || System.Array.IndexOf(MismatchCodes, code) >= 0)
                {
                    var text = status;
                    HidePreview();
                    phase = Phase.Unknown;
                    Verify(text);
                }
            });
        }

        /// <summary>応答が得られなかった。古い案を消し、確認か中止だけを許す。</summary>
        void EnterUnknown(string why)
        {
            HidePreview();
            phase = Phase.Unknown;
            Debug.LogWarning($"[Plaza] state unknown: {why} request={outstandingId} session={sessionId}");
            if (recoverAttempts >= MaxRecoverAttempts) { AbortTrial("recover_failed"); return; }
            status = ForMode($"状態不明: {why}。この操作が処理されたか分かりません（request {outstandingId ?? "-"}）。「結果を確認する」か「中止」を選んでください。",
                             "通信が途切れました。操作が届いたか確認できていません。「結果を確認する」を押してください。");
        }

        /// <summary>同じ request_id で結果を取り直す。答えの無い操作がなければ、状態の照合だけを行う。</summary>
        public void RecoverUnknown()
        {
            if (!CanRecover) return;
            recoverAttempts++;
            if (outstanding != null) outstanding();
            else Verify(ForMode("状態を確認しました。", "確認できました。続けてください。"));
        }

        static string PendingIdOf(StateResponse r)
            => r.pending_proposal_ids != null && r.pending_proposal_ids.Length > 0 ? r.pending_proposal_ids[0] : null;

        /// <summary>サーバの確定版と提示中の案が、画面のものと一致したときだけ再開する。</summary>
        void Verify(string resumeText)
        {
            Run<StateResponse>("GET", $"/sessions/{sessionId}/state", null, (r, err) =>
            {
                if (err != null || r == null || r.status != "ok" || r.scene == null) { EnterUnknown(err ?? "状態を取得できません"); return; }
                if (r.aborted || r.scene.scene_revision != committedRevision || PendingIdOf(r) != pending?.proposal_id)
                {
                    AbortTrial($"mismatch server r{r.scene.scene_revision}/{PendingIdOf(r) ?? "-"} client r{committedRevision}/{pending?.proposal_id ?? "-"}");
                    return;
                }
                PlazaSceneIO.Apply(r.scene);
                if (r.research != null && r.research.features != null && r.research.features.Length > 0 && pending == null) research = r.research;
                recoverAttempts = 0;
                phase = pending != null ? Phase.Preview : Phase.Idle;
                if (pending != null) ShowPreview(pending);
                status = resumeText + ForMode("（サーバの状態と一致を確認）", "");
            });
        }

        /// <summary>技術的失敗として試行を中止する。サーバへは届けば記録する（届かなくても画面は止める）。</summary>
        public void AbortTrial(string why)
        {
            var rid = outstandingId;
            ClearPreview();
            phase = Phase.Aborted;
            outstanding = null;
            busy = false;
            Debug.LogWarning($"[Plaza] trial aborted: {why} request={rid} session={sessionId}");
            status = ForMode($"技術的失敗として中止しました（{why}、session {sessionId}、request {rid ?? "-"}）。この試行は成功・失敗・負けのどれにも入れず、記録して新規セッションを開始してください。",
                             $"通信の問題のため、この課題を中止します。担当者に知らせてください（番号 {sessionId}）。");
            if (sessionId != null)
                StartCoroutine(api.Send<AbortResponse>("POST", $"/sessions/{sessionId}/abort",
                    new AbortRequest { request_id = PlazaApiClient.NewRequestId(), detail = $"{why} request={rid}" }, (r, e) => { }));
        }

        string ForMode(string researcher, string participant) => participantMode ? participant : researcher;

        bool Failed(string err, string st, ErrorDto e)
        {
            if (err != null) { status = "エラー: " + err; return true; }
            if (st != "ok") { status = ForMode($"失敗 [{e?.code}] {e?.message}（確定状態・重みは不変）", "処理に失敗しました。もう一度お願いします。"); return true; }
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

        /// <summary>案の表示だけを消す（提示中かどうかは照合してから決める）。</summary>
        void HidePreview()
        {
            foreach (var g in ghosts) if (g != null) Destroy(g);
            ghosts.Clear();
        }

        void ClearPreview()
        {
            HidePreview();
            pending = null;
            phase = Phase.Idle;
        }

        // ---------- 画面
        /// <summary>実際に描いたボタンの状態（自動確認用）。描かれていないボタンは入らない。</summary>
        public struct ButtonInfo { public bool enabled; public string label; public Rect rect; }
        readonly Dictionary<string, ButtonInfo> drawnButtons = new Dictionary<string, ButtonInfo>();
        Vector2 guiOrigin, panelScroll;
        public bool TryGetButton(string id, out ButtonInfo b) => drawnButtons.TryGetValue(id, out b);
        public int DrawnFrame { get; private set; }
        string pressRequest;
        public void RequestPress(string id) { pressRequest = id; }
        public bool PressPending => pressRequest != null;

        bool Btn(string id, string label, GUIStyle style = null, params GUILayoutOption[] options)
        {
            bool clicked = GUILayout.Button(label, style ?? GUI.skin.button, options);
            if (Event.current.type == EventType.Repaint)
            {
                var r = GUILayoutUtility.GetLastRect();
                r.position = GUIUtility.GUIToScreenPoint(r.position) - guiOrigin;
                drawnButtons[id] = new ButtonInfo { enabled = GUI.enabled, label = label, rect = r };
                if (pressRequest == id)
                {
                    // 自動確認用: 有効として描かれたときだけ、押された場合と同じ処理へ進む（実際のマウス入力の代わりではない）
                    pressRequest = null;
                    clicked = GUI.enabled;
                }
            }
            return clicked;
        }

        void OnGUI()
        {
            if (Event.current.type == EventType.Repaint)
            {
                drawnButtons.Clear();
                DrawnFrame = Time.frameCount;
                guiOrigin = GUIUtility.GUIToScreenPoint(Vector2.zero);
            }
            panelRect.height = Mathf.Max(400f, Screen.height - 20f);
            GUILayout.BeginArea(panelRect, GUI.skin.box);
            panelScroll = GUILayout.BeginScrollView(panelScroll);      // 画面が低くても、すべてのボタンに届くように
            if (participantMode)
                GUILayout.Label($"<b>広場の配置編集</b>  条件 {conditionCode}  {task?.title ?? taskId}", Rich());
            if (task != null && task.card_lines != null)
            {
                GUILayout.BeginVertical(GUI.skin.box);
                foreach (var line in task.card_lines) GUILayout.Label(line, Small());
                showPhrases = GUILayout.Toggle(showPhrases, "使える言い方の例を表示");
                if (showPhrases && task.phrase_examples != null)
                    GUILayout.Label("例: " + string.Join(" / ", task.phrase_examples), Small());
                GUILayout.EndVertical();
            }
            else if (!participantMode)
            {
                GUILayout.Label($"<b>都市広場編集 MVP</b>  解釈: {research?.interpreter_id ?? "-"}（{InterpreterLabel()}）", Rich());
                GUILayout.BeginHorizontal();
                GUILayout.Label("Server", GUILayout.Width(50));
                serverUrl = GUILayout.TextField(serverUrl);
                GUILayout.EndHorizontal();
            }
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

            GUI.enabled = CanStartNew;
            if (!participantMode)
            {
                if (research != null && sessionId != null)
                    GUILayout.Label($"<b>このセッション: {CondLabel(research.selection_condition)}"
                                    + (research.selection_condition == "explicit_state" ? $" / {LabelOf(research.active_learner_id)}" : "")
                                    + "</b>（途中変更不可）", Rich());
                GUILayout.Label("次に開始するセッションの条件");
                GUILayout.BeginHorizontal();
                for (int i = 0; i < ConditionIds.Length; i++)
                    if (GUILayout.Toggle(conditionChoice == ConditionIds[i], ConditionLabels[i], GUI.skin.button))
                        conditionChoice = ConditionIds[i];
                GUILayout.EndHorizontal();
                GUILayout.BeginHorizontal();
                GUILayout.Label("学習方式", GUILayout.Width(52));
                for (int i = 2; i < LearnerIds.Length; i++)
                    if (GUILayout.Toggle(learnerChoice == LearnerIds[i], LearnerLabels[i], GUI.skin.button))
                        learnerChoice = LearnerIds[i];
                GUILayout.EndHorizontal();
                GUILayout.BeginHorizontal();
                GUILayout.Label("参加者", GUILayout.Width(40));
                participantId = GUILayout.TextField(participantId, GUILayout.Width(60));
                GUILayout.Label("課題", GUILayout.Width(30));
                taskId = GUILayout.TextField(taskId, GUILayout.Width(50));
                GUILayout.Label("条件コード", GUILayout.Width(60));
                conditionCode = GUILayout.TextField(conditionCode, GUILayout.Width(30));
                GUILayout.EndHorizontal();
                participantMode = GUILayout.Toggle(participantMode, "利用者モード（重み・条件名・研究者情報を隠す）");
            }
            if (Btn("new_session", "初期配置に戻して新規セッション開始"))
                ResetAndStart(conditionChoice, learnerChoice, participantMode, participantId, taskId, conditionCode);
            if (!participantMode && Btn("new_session_here", "現在の配置のままセッション開始（研究者用）"))
            {
                MakeApi();
                outstanding = null;
                recoverAttempts = 0;
                StartSession();
            }

            bool hasSession = sessionId != null;
            GUI.enabled = CanSendUtterance;
            GUILayout.Label(participantMode ? (phase == Phase.Preview ? "案への希望（訂正・取り消し）も入力できます" : "希望を入力してください")
                : $"発話（好み・配置評価・編集指示{(phase == Phase.Preview ? "・案への訂正や撤回" : "")}。解釈: {InterpreterLabel()}）");
            utterance = GUILayout.TextField(utterance);
            if (Btn("send", participantMode ? "送信" : "送信（好みの記録 または 提案の作成）")) ProposeUtterance();
            GUILayout.BeginHorizontal();
            for (int i = 0; i < 3; i++) if (GUILayout.Button(DemoUtterances[i], Small())) utterance = DemoUtterances[i];
            GUILayout.EndHorizontal();
            GUILayout.BeginHorizontal();
            for (int i = 3; i < DemoUtterances.Length; i++) if (GUILayout.Button(DemoUtterances[i], Small())) utterance = DemoUtterances[i];
            GUILayout.EndHorizontal();
            GUI.enabled = !busy && hasSession && phase == Phase.Idle;
            if (!participantMode)
            {
                GUILayout.Label("構造化移動指示（選択物体、モック）");
                GUILayout.BeginHorizontal();
                if (Btn("structured", "+x 2m")) ProposeStructured(2, 0);
                if (GUILayout.Button("-x 2m")) ProposeStructured(-2, 0);
                if (GUILayout.Button("+z 2m")) ProposeStructured(0, 2);
                if (GUILayout.Button("-z 2m")) ProposeStructured(0, -2);
                GUILayout.EndHorizontal();
            }

            GUI.enabled = CanFeedback;
            GUILayout.BeginHorizontal();
            if (Btn("accept", "採用", null, GUILayout.Height(30))) SendFeedback("accept");
            if (Btn("reject", "却下", null, GUILayout.Height(30))) SendFeedback("reject");
            GUILayout.EndHorizontal();
            if (research != null && research.distance_lines != null && research.distance_lines.Length > 0)
            {
                GUILayout.Label(participantMode ? "木との距離はどうですか（採用・却下とは別に伝えられます）" : "提示中の案の、木との距離への評価（距離の受容証拠。採否とは別）");
                GUILayout.BeginHorizontal();
                if (Btn("dist_close", "木に近すぎる")) SendDistanceFeedback("too_close");
                if (Btn("dist_far", "木から遠すぎる")) SendDistanceFeedback("too_far");
                if (Btn("dist_ok", "この距離ならよい")) SendDistanceFeedback("acceptable");
                GUILayout.EndHorizontal();
            }
            if (HasDistanceQuestion)
            {
                GUI.enabled = CanSendUtterance;
                GUILayout.Label("確認: " + research.distance_question_text, Wrap());
                GUILayout.BeginHorizontal();
                if (Btn("scope_object", "このベンチだけ")) AnswerDistanceScope("this_object");
                if (Btn("scope_task", "今回のほかのベンチにも")) AnswerDistanceScope("task");
                if (Btn("scope_general", "普段の好み")) AnswerDistanceScope("general");
                if (Btn("scope_cancel", "答えない")) AnswerDistanceScope("cancel");
                GUILayout.EndHorizontal();
            }

            if (phase == Phase.Unknown)
            {
                GUI.enabled = CanRecover;
                GUILayout.BeginHorizontal();
                if (Btn("recover", "結果を確認する", null, GUILayout.Height(30))) RecoverUnknown();
                if (Btn("abort", "中止（担当者用）", null, GUILayout.Height(30))) AbortTrial("operator");
                GUILayout.EndHorizontal();
            }

            GUI.enabled = !busy && hasSession && phase == Phase.Idle;
            if (!participantMode && Btn("resync", "確定状態を再読込（Pythonから）")) Resync();
            GUI.enabled = CanEndTask;
            if (!participantMode && research != null && !string.IsNullOrEmpty(research.task_id)
                && Btn("end_task", $"この配置課題を終了（{research.task_id}。方針と今回の評価だけ消え、好みは残る）")) EndTask();
            GUI.enabled = true;
            if (!participantMode) showResearch = GUILayout.Toggle(showResearch, "研究者パネルを表示（特徴・重み・根拠）");

            GUILayout.Space(6);
            GUILayout.Label(status, Wrap());
            GUILayout.EndScrollView();
            GUILayout.EndArea();

            // 方位表示。両視点とも南から北向きなので 右=+x、奥(画面上/前方)=+z
            var s = new GUIStyle(GUI.skin.label) { fontSize = 16, alignment = TextAnchor.MiddleCenter };
            bool obl = view != null && view.Mode == PlazaViewController.ViewMode.Oblique;
            GUI.Label(new Rect(Screen.width - 150, 10, 140, 24), obl ? "斜め3D（南から）" : "俯瞰", s);
            GUI.Label(new Rect(Screen.width - 150, 34, 140, 24), "↑ 奥 (+z)", s);
            GUI.Label(new Rect(Screen.width - 150, 58, 140, 24), "→ 右 (+x)", s);

            if (ResearchPanelVisible) DrawResearchPanel();
        }

        void DrawResearchPanel()
        {
            float w = 430f;
            var rect = new Rect(Screen.width - w - 10, 90, w, Mathf.Max(200, Screen.height - 100));
            GUILayout.BeginArea(rect, GUI.skin.box);
            researchScroll = GUILayout.BeginScrollView(researchScroll);
            var rich = Rich();
            GUILayout.Label($"<b>研究者パネル</b>  条件: <b>{CondLabel(research.selection_condition)}</b>  learner: {research.active_learner_id}  episode: {research.episode_id}", rich);
            if (research.selection_condition != "explicit_state")
                GUILayout.Label("<color=#b0402a>この条件では重みは候補選択に使っていない（下の重みはすべて比較専用）</color>", rich);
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
            if (!string.IsNullOrEmpty(research.task_id))
            {
                GUILayout.Label($"<b>配置課題 {research.task_id}</b>  有効な課題方針: "
                                + (research.task_policies != null && research.task_policies.Length > 0
                                   ? string.Join("、", research.task_policies) : "なし")
                                + "  この課題で成立した評価: "
                                + (research.task_evaluations != null && research.task_evaluations.Length > 0
                                   ? string.Join("、", research.task_evaluations) : "なし"), rich);
                foreach (var g in research.general_weights)
                    GUILayout.Label($"  {g.name}: 一般的な好み {g.value:+0.000;-0.000;0.000} ／ 課題方針 "
                                    + $"{ResearchViewDto.ValueOf(research.task_weights, g.feature_id):+0.000;-0.000;0.000} ／ 今回の評価 "
                                    + $"{ResearchViewDto.ValueOf(research.evaluation_weights, g.feature_id):+0.000;-0.000;0.000}", rich);
            }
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

            if (research.distance_lines != null && research.distance_lines.Length > 0)
            {
                GUILayout.Label("<b>距離の受容証拠（distance_evidence_v1）</b>  証拠・範囲・系列・推定", rich);
                foreach (var line in research.distance_lines) GUILayout.Label(line, Small());
            }
            if (research.audit_lines != null && research.audit_lines.Length > 0)
            {
                GUILayout.Label("<b>直近の学習（使用中の方式）・提案</b>  根拠ごとの判定と理由", rich);
                foreach (var line in research.audit_lines) GUILayout.Label(line, Small());
            }
            GUILayout.EndScrollView();
            GUILayout.EndArea();
        }

        string InterpreterLabel() => research == null ? "未接続"
            : research.interpreter_id != null && research.interpreter_id.StartsWith("llm:") ? "実LLM" : "限定規則のモック、LLM未接続";

        static GUIStyle Rich() => new GUIStyle(GUI.skin.label) { richText = true };
        static GUIStyle Wrap() => new GUIStyle(GUI.skin.label) { wordWrap = true };
        static string CondLabel(string c)
        {
            int i = System.Array.IndexOf(ConditionIds, c);
            return i >= 0 ? ConditionLabels[i] : c;
        }

        static string LabelOf(string learnerId)
        {
            int i = System.Array.IndexOf(LearnerIds, learnerId);
            return i >= 0 ? $"{LearnerLabels[i]}（{learnerId}）" : learnerId;
        }

        static GUIStyle Small(bool rich = false) => new GUIStyle(GUI.skin.label) { fontSize = 11, wordWrap = true, richText = rich };
    }
}
