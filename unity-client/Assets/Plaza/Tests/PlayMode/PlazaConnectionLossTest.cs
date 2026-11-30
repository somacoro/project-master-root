using System;
using System.Collections;
using System.Text;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace Plaza.Tests
{
    /// <summary>
    /// 応答の喪失・遅延（サーバだけが処理を終えた場合）と、画面の実際のボタンの有効状態。
    /// 中継 analysis/fault_proxy.py（既定 8766 → 8765）を経由する。API は使わない。未起動は失敗として扱う。
    /// </summary>
    public class PlazaConnectionLossTest
    {
        static readonly string Proxy = Environment.GetEnvironmentVariable("PLAZA_PROXY_URL") ?? "http://127.0.0.1:8766";
        const string Locked = "new_session- send- structured- accept- reject- resync- end_task- recover+ abort+";
        const string IdleB = "new_session+ send+ structured+ accept- reject- resync+ end_task+ recover0 abort0";
        const string PreviewB = "new_session+ send+ structured- accept+ reject+ resync- end_task- recover0 abort0";

        static IEnumerator Wait(PlazaApp app, float limit = 20f)
        {
            float t = 0;
            yield return null;
            while (app.Busy && t < limit) { t += Time.unscaledDeltaTime; yield return null; }
            Assert.IsFalse(app.Busy, "timeout: " + app.StatusText);
            yield return null;
        }

        static IEnumerator Http(string method, string url, string body, Action<string> got = null)
        {
            using (var q = new UnityWebRequest(url, method))
            {
                if (body != null) q.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(body));
                q.downloadHandler = new DownloadHandlerBuffer();
                q.timeout = 10;
                yield return q.SendWebRequest();
                Assert.AreEqual(UnityWebRequest.Result.Success, q.result, url + " " + q.error);
                got?.Invoke(q.downloadHandler.text);
            }
        }

        static IEnumerator Fault(string kind, string match, int n = 1) => Http("POST", $"{Proxy}/__fault/{kind}/{match}?n={n}", "{}");

        static IEnumerator State(PlazaApp app, Action<StateResponse> got)
            => Http("GET", $"{Proxy}/sessions/{app.SessionId}/state", null, t => got(JsonUtility.FromJson<StateResponse>(t)));

        static void Select(PlazaApp app, string id)
        {
            var po = PlazaSceneIO.FindObjects()[id];
            Assert.AreEqual(id, app.PickAt(app.viewCamera.WorldToScreenPoint(po.transform.position + Vector3.up * po.dimensionsM.y * 0.5f)));
        }

        static IEnumerator Begin(bool participant, Action<PlazaApp> got, int timeout = 1)
        {
            PlazaGuiTestUtil.Resolution();
            yield return Http("POST", Proxy + "/__fault/clear/all", "{}");
            yield return Http("GET", Proxy + "/health", null);
            yield return SceneManager.LoadSceneAsync("PlazaMVP");
            yield return null;
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            app.SetServerUrl(Proxy);
            app.RequestTimeoutSeconds = 10;
            app.ResetAndStart("explicit_state", "explicit_direct_state", participant, "P00", "", "X");
            yield return null;
            yield return null;
            app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            yield return Wait(app);
            Assert.IsNotNull(app.SessionId, app.StatusText);
            app.RequestTimeoutSeconds = timeout;
            got(app);
        }

        static IEnumerator SayByButton(PlazaApp app, string text)
        {
            app.Utterance = text;
            yield return PlazaGuiTestUtil.Click(app, "send");
            yield return Wait(app);
        }

        [UnityTest]
        public IEnumerator ButtonsFollowState()
        {
            PlazaApp app = null;
            yield return Begin(false, a => app = a, 10);
            yield return PlazaGuiTestUtil.Expect(app, IdleB, "開始直後");
            Select(app, "bench-001");
            yield return SayByButton(app, "このベンチを木へ近づけて");                  // 実際のボタンを押して送る
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            yield return PlazaGuiTestUtil.Expect(app, PreviewB, "プレビュー中は訂正を送れる");
            var p1 = app.LastProposal.proposal_id;
            yield return PlazaGuiTestUtil.Click(app, "end_task");                        // 無効なボタンを押しても何も起きない
            yield return Wait(app);
            Assert.AreEqual("t001", app.Research.task_id);
            yield return SayByButton(app, "もう少し近づけて");
            Assert.AreNotEqual(p1, app.LastProposal.proposal_id, app.StatusText);
            yield return SayByButton(app, "やっぱりやめて");                             // 撤回
            Assert.AreEqual("withdrawn", app.LastResponseStatus, app.StatusText);
            Assert.AreEqual(0, app.GhostCount);
            yield return PlazaGuiTestUtil.Expect(app, IdleB, "撤回後");
            yield return PlazaGuiTestUtil.Click(app, "end_task");
            yield return Wait(app);
            Assert.AreEqual("t002", app.Research.task_id, app.StatusText);
            yield return SayByButton(app, "このベンチを木へ近づけて");
            yield return PlazaGuiTestUtil.Click(app, "accept");
            yield return Wait(app);
            Assert.AreEqual(1, app.CommittedRevision, app.StatusText);
            yield return SayByButton(app, "このベンチを木から離して");
            yield return PlazaGuiTestUtil.Click(app, "reject");
            yield return Wait(app);
            Assert.AreEqual(1, app.CommittedRevision);
            yield return PlazaGuiTestUtil.Expect(app, IdleB, "却下後");
        }

        [UnityTest]
        public IEnumerator ParticipantScreenHasNoConditionOrResearchButtons()
        {
            PlazaApp app = null;
            yield return Begin(true, a => app = a, 10);
            yield return PlazaGuiTestUtil.Expect(app, "send+ accept- reject- structured0 resync0 end_task0 new_session_here0 recover0", "利用者モード");
            Assert.IsFalse(app.ResearchPanelVisible);
            foreach (var id in new[] { "send", "accept", "reject", "new_session" })
            {
                app.TryGetButton(id, out var b);
                foreach (var w in new[] { "explicit", "重み", "選好", "条件", "履歴", "学習", "方式" }) StringAssert.DoesNotContain(w, b.label);
            }
            Select(app, "bench-001");
            yield return Fault("drop_response", "proposals");
            yield return SayByButton(app, "このベンチを木へ近づけて");
            Assert.AreEqual(PlazaApp.Phase.Unknown, app.CurrentPhase);
            yield return PlazaGuiTestUtil.Expect(app, "send- accept- reject- recover+ abort+", "利用者モードの状態不明");
            foreach (var w in new[] { "explicit", "重み", "選好", "request", "learner", "条件" }) StringAssert.DoesNotContain(w, app.StatusText);
        }

        [UnityTest]
        public IEnumerator LostOrDelayedProposalIsRecoveredWithTheSameRequest()
        {
            PlazaApp app = null;
            yield return Begin(false, a => app = a);
            foreach (var kind in new[] { "drop_response", "delay_3" })               // 応答の喪失／短いタイムアウトより遅い応答
            {
                Select(app, "bench-001");
                LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("state unknown"));
                yield return Fault(kind, "proposals");
                yield return SayByButton(app, "このベンチを木へ近づけて");
                Assert.AreEqual(PlazaApp.Phase.Unknown, app.CurrentPhase, kind + app.StatusText);
                Assert.AreEqual(0, app.GhostCount, "古い・不確かな案を見せない");
                yield return PlazaGuiTestUtil.Expect(app, Locked, "状態不明 " + kind);
                StateResponse s0 = null;
                yield return State(app, s => s0 = s);
                Assert.AreEqual(1, s0.pending_proposal_ids.Length, "サーバだけが提案を完了している");
                yield return PlazaGuiTestUtil.Click(app, "send");                     // 無効なボタンでは進まない
                yield return PlazaGuiTestUtil.Click(app, "accept");
                Assert.AreEqual(PlazaApp.Phase.Unknown, app.CurrentPhase);
                yield return PlazaGuiTestUtil.Click(app, "recover");
                yield return Wait(app);
                yield return Wait(app);
                Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
                Assert.AreEqual(s0.pending_proposal_ids[0], app.LastProposal.proposal_id, "同じ提案を取り直した（作り直していない）");
                Assert.AreEqual(1, app.GhostCount);
                yield return PlazaGuiTestUtil.Expect(app, PreviewB, "復旧後");
                app.RequestTimeoutSeconds = 10;
                yield return PlazaGuiTestUtil.Click(app, "reject");
                yield return Wait(app);
                app.RequestTimeoutSeconds = 1;
            }
        }

        [UnityTest]
        public IEnumerator LostAcceptIsCommittedOnceAndScreenMatchesServer()
        {
            PlazaApp app = null;
            yield return Begin(false, a => app = a);
            Select(app, "bench-001");
            yield return SayByButton(app, "木陰が好きなので、このベンチを木へ近づけて");
            var before = PlazaSceneIO.FindObjects()["bench-001"].transform.position;
            LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("state unknown"));
            yield return Fault("delay_3", "feedback");
            yield return PlazaGuiTestUtil.Click(app, "accept");
            yield return Wait(app);
            Assert.AreEqual(PlazaApp.Phase.Unknown, app.CurrentPhase, app.StatusText);
            Assert.AreEqual(0, app.GhostCount);
            Assert.AreEqual(before, PlazaSceneIO.FindObjects()["bench-001"].transform.position, "確認前に採用済みと見せない");
            yield return PlazaGuiTestUtil.Expect(app, Locked, "採用の応答待ちで状態不明");
            StateResponse s0 = null;
            yield return State(app, s => s0 = s);
            Assert.AreEqual(1, s0.scene.scene_revision, "サーバだけが採用を完了している");
            yield return PlazaGuiTestUtil.Click(app, "recover");
            yield return Wait(app);
            yield return Wait(app);
            Assert.AreEqual(PlazaApp.Phase.Idle, app.CurrentPhase, app.StatusText);
            Assert.AreEqual(1, app.CommittedRevision, "二重に採用していない");
            Assert.AreNotEqual(before, PlazaSceneIO.FindObjects()["bench-001"].transform.position);
            yield return PlazaGuiTestUtil.Expect(app, IdleB, "復旧後");
            StateResponse s1 = null;
            yield return State(app, s => s1 = s);
            Assert.AreEqual(1, s1.scene.scene_revision);
        }

        [UnityTest]
        public IEnumerator LostCorrectionAndLostTaskEnd()
        {
            PlazaApp app = null;
            yield return Begin(false, a => app = a);
            Select(app, "bench-001");
            yield return SayByButton(app, "このベンチを木へ近づけて");
            var p1 = app.LastProposal.proposal_id;
            LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("state unknown"));
            yield return Fault("drop_response", "proposals");
            yield return SayByButton(app, "こんにちは");                              // サーバでは失敗として処理済み。元の案は提示中のまま
            Assert.AreEqual(PlazaApp.Phase.Unknown, app.CurrentPhase);
            yield return PlazaGuiTestUtil.Click(app, "recover");
            yield return Wait(app);
            yield return Wait(app);
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            Assert.AreEqual(p1, app.LastProposal.proposal_id);
            Assert.AreEqual(1, app.GhostCount, "照合できた案だけを再表示");
            yield return PlazaGuiTestUtil.Click(app, "reject");
            yield return Wait(app);

            LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("state unknown"));
            yield return Fault("drop_response", "task/reset");
            yield return PlazaGuiTestUtil.Click(app, "end_task");
            yield return Wait(app);
            Assert.AreEqual(PlazaApp.Phase.Unknown, app.CurrentPhase, app.StatusText);
            yield return PlazaGuiTestUtil.Click(app, "recover");
            yield return Wait(app);
            yield return Wait(app);
            Assert.AreEqual(PlazaApp.Phase.Idle, app.CurrentPhase, app.StatusText);
            Assert.AreEqual("t002", app.Research.task_id, "課題は1回だけ進む");
        }

        [UnityTest]
        public IEnumerator UnrecoverableTrialIsAborted()
        {
            PlazaApp app = null;
            yield return Begin(false, a => app = a);
            Select(app, "bench-001");
            LogAssert.ignoreFailingMessages = true;
            yield return Fault("drop_response", "proposals", 10);                     // 再送の応答も失われ続ける
            yield return SayByButton(app, "このベンチを木へ近づけて");
            for (int i = 0; i < 3; i++)
            {
                Assert.AreEqual(PlazaApp.Phase.Unknown, app.CurrentPhase, $"{i} {app.StatusText}");
                yield return PlazaGuiTestUtil.Click(app, "recover");
                yield return Wait(app);
            }
            Assert.AreEqual(PlazaApp.Phase.Aborted, app.CurrentPhase, app.StatusText);
            Assert.AreEqual(0, app.GhostCount);
            yield return PlazaGuiTestUtil.Expect(app, "new_session+ send- structured- accept- reject- resync- end_task- recover0 abort0", "中止後は新規セッションだけ");
            for (int i = 0; i < 20; i++) yield return null;
            StateResponse s = null;
            yield return State(app, x => s = x);
            Assert.IsTrue(s.aborted, "サーバにも技術的失敗として残る");
            Assert.AreEqual(0, s.scene.scene_revision);

            yield return Http("POST", Proxy + "/__fault/clear/all", "{}");
            PlazaApp b = null;
            yield return Begin(false, a => b = a);                                    // 操作者による中止
            Select(b, "bench-001");
            yield return Fault("drop_response", "proposals");
            yield return SayByButton(b, "このベンチを木へ近づけて");
            yield return PlazaGuiTestUtil.Click(b, "abort");
            Assert.AreEqual(PlazaApp.Phase.Aborted, b.CurrentPhase);
            LogAssert.ignoreFailingMessages = false;
        }

        [UnityTest]
        public IEnumerator ScreenThatDisagreesWithServerStops()
        {
            PlazaApp app = null;
            yield return Begin(false, a => app = a, 10);
            Select(app, "bench-001");
            yield return SayByButton(app, "このベンチを木へ近づけて");
            LogAssert.ignoreFailingMessages = true;
            // 画面の知らないところで、サーバ側の案が却下された
            yield return Http("POST", $"{Proxy}/sessions/{app.SessionId}/feedback",
                "{\"request_id\":\"outside\",\"proposal_id\":\"" + app.LastProposal.proposal_id + "\",\"decision\":\"reject\"}");
            yield return PlazaGuiTestUtil.Click(app, "accept");
            yield return Wait(app);
            yield return Wait(app);
            Assert.AreEqual(PlazaApp.Phase.Aborted, app.CurrentPhase, app.StatusText);
            Assert.AreEqual(0, app.GhostCount, "古い案のまま操作を続けない");
            LogAssert.ignoreFailingMessages = false;
        }
    }
}
