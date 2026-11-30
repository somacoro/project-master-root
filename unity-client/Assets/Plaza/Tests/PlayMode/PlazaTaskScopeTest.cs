using System;
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace Plaza.Tests
{
    /// <summary>
    /// 一般的好み・課題方針・今回の評価・操作の例外・撤回・課題終了・新規セッション（リセット）の経路と、
    /// プレビュー中の訂正入力、利用者モードの中立文。規則解釈のサーバ（API不要）が前提。画面の見やすさは人手の確認。
    /// </summary>
    public class PlazaTaskScopeTest
    {
        static readonly string Url = Environment.GetEnvironmentVariable("PLAZA_SERVER_URL") ?? "http://127.0.0.1:8765";
        const string Shade = "shade_proximity", Central = "central_openness";

        static IEnumerator Wait(PlazaApp app)
        {
            float t = 0;
            yield return null;
            while (app.Busy && t < 20f) { t += Time.unscaledDeltaTime; yield return null; }
            Assert.IsFalse(app.Busy, "timeout: " + app.StatusText);
            yield return null;
        }

        static IEnumerator Say(PlazaApp app, string text)
        {
            Assert.IsTrue(app.CanSendUtterance, "画面の送信ボタンが有効であること（" + app.CurrentPhase + "）: " + text);
            app.Utterance = text;
            app.ProposeUtterance();
            yield return Wait(app);
        }

        static void Select(PlazaApp app, string id)
        {
            var po = PlazaSceneIO.FindObjects()[id];
            Assert.AreEqual(id, app.PickAt(app.viewCamera.WorldToScreenPoint(po.transform.position + Vector3.up * po.dimensionsM.y * 0.5f)));
        }

        static float G(PlazaApp a, string f) => ResearchViewDto.ValueOf(a.Research.general_weights, f);
        static float T(PlazaApp a, string f) => ResearchViewDto.ValueOf(a.Research.task_weights, f);
        static float E(PlazaApp a, string f) => ResearchViewDto.ValueOf(a.Research.evaluation_weights, f);
        static float Used(PlazaApp a, string f) => ResearchViewDto.ValueOf(a.Research.active_weights, f);

        static IEnumerator Start(bool participant, Action<PlazaApp> got, string learner = "explicit_direct_state")
        {
            using (var h = UnityWebRequest.Get(Url + "/health"))
            {
                h.timeout = 3;
                yield return h.SendWebRequest();
                if (h.result != UnityWebRequest.Result.Success)
                    Assert.Fail("Python server not running at " + Url + "（サーバ未起動は失敗として扱う）");
            }
            yield return SceneManager.LoadSceneAsync("PlazaMVP");
            yield return null;
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            app.SetServerUrl(Url);
            app.ResetAndStart("explicit_state", learner, participant, "P00", "", "X");
            yield return null;
            yield return null;
            app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            yield return Wait(app);
            Assert.IsNotNull(app.SessionId, app.StatusText);
            got(app);
        }

        [UnityTest]
        public IEnumerator TaskEndClearsPolicyAndKeepsPreference()
        {
            PlazaApp app = null;
            yield return Start(false, a => app = a);
            Assert.AreEqual("t001", app.Research.task_id);
            yield return Say(app, "木陰が好き");                                   // 一般的好み
            yield return Say(app, "イベント用に中央は空けておきたい");                // 課題方針
            Assert.AreEqual(0.3f, G(app, Shade), 1e-4f);
            Assert.AreEqual(0f, G(app, Central), 1e-6f);
            Assert.AreEqual(0.3f, T(app, Central), 1e-4f);
            Assert.AreEqual(1, app.Research.task_policies.Length);

            Select(app, "bench-002");
            yield return Say(app, "このベンチをいい感じに配置して");                 // 任せる依頼
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            Assert.IsFalse(app.CanEndTask, "提示中の案があるときは課題を終了できない");
            app.EndTask();
            yield return Wait(app);
            Assert.AreEqual("t001", app.Research.task_id);
            app.SendFeedback("reject");
            yield return Wait(app);

            var before = PlazaSceneIO.FindObjects()["bench-002"].transform.position;
            app.EndTask();
            yield return Wait(app);
            Assert.AreEqual("ok", app.LastResponseStatus, app.StatusText);
            Assert.AreEqual("t002", app.Research.task_id);
            Assert.AreEqual(0, app.Research.task_policies.Length);
            Assert.AreEqual(0f, T(app, Central), 1e-6f, "方針だけ失効");
            Assert.AreEqual(0.3f, G(app, Shade), 1e-4f, "一般的好みは残る");
            Assert.AreEqual(0f, Used(app, Central), 1e-6f);
            Assert.AreEqual(0.3f, Used(app, Shade), 1e-4f);
            Assert.AreEqual(before, PlazaSceneIO.FindObjects()["bench-002"].transform.position, "配置は変わらない");
            StringAssert.Contains("方針と今回の評価だけ失効", app.StatusText);

            // 撤回
            yield return Say(app, "イベント用に中央は空けておきたい");
            Assert.AreEqual(0.3f, T(app, Central), 1e-4f);
            yield return Say(app, "もう中央は空けなくていい");
            Assert.AreEqual(0f, T(app, Central), 1e-6f);

            // 操作の例外: 採用しても好みは変わらない
            Select(app, "bench-001");
            yield return Say(app, "今日は一時的に少し木から離して");
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            app.SendFeedback("accept");
            yield return Wait(app);
            Assert.AreEqual(0.3f, G(app, Shade), 1e-4f);

            // 今回の配置への評価（v12）: 発言だけでは変わらない。関連する編集の採用で、この課題の間だけ使う
            yield return Say(app, "この配置は中央が狭い");
            Assert.AreEqual(0f, G(app, Central), 1e-6f);
            Assert.AreEqual(0f, T(app, Central), 1e-6f);
            Assert.AreEqual(0f, E(app, Central), 1e-6f, "採用前は直接方式でも 0");
            Assert.AreEqual(0f, Used(app, Central), 1e-6f);
            Select(app, "bench-001");
            yield return Say(app, "このベンチで中央を空けて");
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            Assert.AreEqual(0f, E(app, Central), 1e-6f);
            app.SendFeedback("accept");
            yield return Wait(app);
            Assert.AreEqual(0.3f, E(app, Central), 1e-4f, app.StatusText);
            Assert.AreEqual(0f, G(app, Central), 1e-6f, "一般的好みへは入らない");
            Assert.AreEqual(0f, T(app, Central), 1e-6f, "課題方針へは入らない");
            Assert.AreEqual(0.3f, Used(app, Central), 1e-4f);
            Assert.AreEqual(1, app.Research.task_evaluations.Length);
            app.EndTask();
            yield return Wait(app);
            Assert.AreEqual(0f, E(app, Central), 1e-6f, "課題終了で失効");
            Assert.AreEqual(0f, Used(app, Central), 1e-6f);
            Assert.AreEqual(0.3f, G(app, Shade), 1e-4f, "一般的好みは残る");

            // リセット（新規セッション）: 何も引き継がない
            PlazaApp b = null;
            yield return Start(false, a => b = a);
            Assert.AreEqual("t001", b.Research.task_id);
            Assert.AreEqual(0f, G(b, Shade), 1e-6f);
            Assert.AreEqual(0, b.Research.evidence.Length);
        }

        [UnityTest]
        public IEnumerator CorrectionCanBeSentDuringPreviewAndFailureKeepsProposal()
        {
            PlazaApp app = null;
            yield return Start(false, a => app = a);
            Select(app, "bench-001");
            yield return Say(app, "このベンチを木へ近づけて");
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            var p1 = app.LastProposal.proposal_id;
            yield return Say(app, "もう少し近づけて");                               // 画面の送信条件 CanSendUtterance を通って訂正
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            Assert.AreNotEqual(p1, app.LastProposal.proposal_id);
            Assert.AreEqual(1, app.GhostCount);
            yield return Say(app, "こんにちは");                                     // 失敗しても案は残り、採用できる
            Assert.AreEqual("failed", app.LastResponseStatus);
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase);
            Assert.AreEqual(1, app.GhostCount);
            yield return Say(app, "木陰が好き");                                     // 好みの記録でも案は残る
            Assert.AreEqual("knowledge_recorded", app.LastResponseStatus, app.StatusText);
            Assert.AreEqual(1, app.GhostCount);
            app.SendFeedback("accept");
            yield return Wait(app);
            Assert.AreEqual(1, app.CommittedRevision, app.StatusText);
            Assert.AreEqual(0, app.GhostCount);
        }

        [UnityTest]
        public IEnumerator ParticipantStatusHidesResearchTerms()
        {
            PlazaApp app = null;
            yield return Start(true, a => app = a);
            Action check = () =>
            {
                foreach (var w in new[] { "explicit", "重み", "選好", "learner", "根拠", "木陰近接度", "一般的な好み", "課題方針", "研究者" })
                    StringAssert.DoesNotContain(w, app.StatusText);
            };
            check();
            yield return Say(app, "木陰が好き");
            check();
            Select(app, "bench-001");
            yield return Say(app, "このベンチを木へ近づけて");
            check();
            app.SendFeedback("accept");
            yield return Wait(app);
            check();
            yield return Say(app, "こんにちは");
            check();
            yield return Say(app, "このベンチを木から離して");
            check();
            app.SendFeedback("reject");
            yield return Wait(app);
            check();
        }
    }
}
