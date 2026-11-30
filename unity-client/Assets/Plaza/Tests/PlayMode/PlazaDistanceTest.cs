using System;
using System.Collections;
using System.Linq;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace Plaza.Tests
{
    /// <summary>
    /// distance_evidence_v1 の画面経路: 提示中の案への距離の評価ボタン → 範囲の確認と回答 → 別のベンチへの提案で課題層を使う、
    /// 通常の採用だけでは距離の証拠を作らない、撤回。v13 の規則解釈サーバ（API 不要）が前提。ボタンは描かれた有効状態を通して押す
    /// （OS のマウス入力ではない。実際のクリック・日本語入力・見やすさは人の確認項目）。
    /// </summary>
    public class PlazaDistanceTest
    {
        static readonly string Url = Environment.GetEnvironmentVariable("PLAZA_SERVER_URL") ?? "http://127.0.0.1:8765";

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
            Assert.IsTrue(app.CanSendUtterance, "送信できること: " + text);
            app.Utterance = text;
            app.ProposeUtterance();
            yield return Wait(app);
        }

        static void Select(PlazaApp app, string id)
        {
            var po = PlazaSceneIO.FindObjects()[id];
            Assert.AreEqual(id, app.PickAt(app.viewCamera.WorldToScreenPoint(po.transform.position + Vector3.up * po.dimensionsM.y * 0.5f)));
        }

        static IEnumerator Start(Action<PlazaApp> got)
        {
            using (var h = UnityWebRequest.Get(Url + "/health"))
            {
                h.timeout = 3;
                yield return h.SendWebRequest();
                if (h.result != UnityWebRequest.Result.Success) Assert.Fail("Python server not running at " + Url);
            }
            PlazaGuiTestUtil.Resolution();
            yield return SceneManager.LoadSceneAsync("PlazaMVP");
            yield return null;
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            app.SetServerUrl(Url);
            app.ResetAndStart("distance_S", "explicit_retained_delta", false, "P00", "", "X");
            yield return null;
            yield return null;
            app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            yield return Wait(app);
            Assert.IsNotNull(app.SessionId, app.StatusText);
            got(app);
        }

        static string Lines(PlazaApp a) => string.Join("\n", a.Research.distance_lines ?? new string[0]);

        [UnityTest]
        public IEnumerator EvaluateAnswerScopeAndTransferWithinTask()
        {
            PlazaApp app = null;
            yield return Start(a => app = a);
            yield return PlazaGuiTestUtil.Expect(app, "dist_ok- scope_task0", "提示前: 評価ボタンは無効、確認は出ない");
            Select(app, "bench-001");
            yield return Say(app, "このベンチを木へ近づけて");
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            yield return PlazaGuiTestUtil.Expect(app, "accept+ dist_close+ dist_far+ dist_ok+", "提示中: 距離の評価ボタンが押せる");
            int rev = app.CommittedRevision;
            yield return PlazaGuiTestUtil.Click(app, "dist_ok");
            yield return Wait(app);
            Assert.AreEqual("knowledge_recorded", app.LastResponseStatus, app.StatusText);
            Assert.AreEqual(rev, app.CommittedRevision, "評価だけでは確定版は進まない");
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, "評価しても案は残る");
            StringAssert.Contains("この距離でよい", Lines(app));
            Assert.IsTrue(app.HasDistanceQuestion, "範囲の確認が出る");
            yield return PlazaGuiTestUtil.Expect(app, "scope_object+ scope_task+ scope_general+ scope_cancel+", "確認への回答ボタン");
            yield return PlazaGuiTestUtil.Click(app, "scope_task");
            yield return Wait(app);
            Assert.IsFalse(app.HasDistanceQuestion, "回答で確認が閉じる");
            StringAssert.Contains("範囲=task", Lines(app));
            yield return PlazaGuiTestUtil.Click(app, "accept");
            yield return Wait(app);
            Assert.AreEqual(rev + 1, app.CommittedRevision);
            Select(app, "bench-002");
            yield return Say(app, "このベンチをいい感じに配置して");
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            StringAssert.Contains("層=task", Lines(app));
        }

        [UnityTest]
        public IEnumerator PlainAcceptMakesNoDistanceEvidenceAndRetractWorks()
        {
            PlazaApp app = null;
            yield return Start(a => app = a);
            Select(app, "bench-001");
            yield return Say(app, "このベンチを木へ近づけて");
            yield return PlazaGuiTestUtil.Click(app, "accept");
            yield return Wait(app);
            Assert.IsFalse(Lines(app).Contains(" dv0"), "通常の採用だけでは距離の証拠を作らない:\n" + Lines(app));
            Select(app, "bench-001");
            yield return Say(app, "このベンチを木へ近づけて");
            yield return Say(app, "普段から、この距離ならよい");
            StringAssert.Contains("範囲=general 系列=rf002 状態=active", Lines(app));
            yield return Say(app, "さっきの評価は取り消して");
            StringAssert.Contains("状態=retracted", Lines(app));
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, "評価の取消は案の撤回ではない");
        }
    }
}
