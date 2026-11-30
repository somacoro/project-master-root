using System;
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace Plaza.Tests
{
    /// <summary>2026-11-19 手動確認の報告3件を PlazaApp 経由で再確認する。サーバ未起動なら失敗。</summary>
    public class PlazaReportedIssuesTest
    {
        static readonly string Url = Environment.GetEnvironmentVariable("PLAZA_SERVER_URL") ?? "http://127.0.0.1:8765";

        static IEnumerator WaitIdle(PlazaApp app)
        {
            float t = 0;
            yield return null;
            while (app.Busy && t < 20f) { t += Time.unscaledDeltaTime; yield return null; }
            Assert.IsFalse(app.Busy, "timeout: " + app.StatusText);
            yield return null;
        }

        static IEnumerator Say(PlazaApp app, string text)
        {
            app.Utterance = text;
            app.ProposeUtterance();
            yield return WaitIdle(app);
        }

        static Vector2 ScreenOf(Camera cam, string id)
        {
            var po = PlazaSceneIO.FindObjects()[id];
            return cam.WorldToScreenPoint(po.transform.position + Vector3.up * po.dimensionsM.y * 0.5f);
        }

        static IEnumerator Fresh(string learner, Action<PlazaApp> got)
        {
            yield return SceneManager.LoadSceneAsync("PlazaMVP");
            yield return null;
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            app.SetServerUrl(Url);
            app.LearnerChoice = learner;
            app.StartSession();
            yield return WaitIdle(app);
            Assert.IsNotNull(app.SessionId, app.StatusText);
            got(app);
        }

        static void AssertActiveZero(PlazaApp app)
        {
            foreach (var w in app.Research.active_weights) Assert.AreEqual(0f, w.value, w.feature_id);
        }

        static IEnumerator ServerUp()
        {
            using (var h = UnityWebRequest.Get(Url + "/health"))
            {
                h.timeout = 3;
                yield return h.SendWebRequest();
                if (h.result != UnityWebRequest.Result.Success)
                    Assert.Fail("Python server not running at " + Url + "（サーバ未起動は失敗として扱う）");
            }
        }

        [UnityTest]
        public IEnumerator Issue2_ExplicitDoesNotLearnFromUnrelatedMove()
        {
            yield return ServerUp();
            PlazaApp app = null;
            yield return Fresh("explicit_retained_delta", a => app = a);
            var cam = app.viewCamera;
            yield return Say(app, "木陰が好き");
            Assert.AreEqual("bench-001", app.PickAt(ScreenOf(cam, "bench-001")));
            yield return Say(app, "少し左へ動かして");          // 偶然 木陰近接度が上がる
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            app.SendFeedback("accept");
            yield return WaitIdle(app);
            Assert.AreEqual(1, app.CommittedRevision);
            AssertActiveZero(app);
            var audit = string.Join("\n", app.Research.audit_lines);
            StringAssert.Contains("ev001 shade_proximity → unrelated", audit);
            Assert.Greater(app.Research.Weight("no_separation", "shade_proximity"), 0f);   // 比較専用は更新
        }

        [UnityTest]
        public IEnumerator Issue3_NoUpdateActiveWeightsStayZero()
        {
            yield return ServerUp();
            PlazaApp app = null;
            yield return Fresh("no_update", a => app = a);
            var cam = app.viewCamera;
            yield return Say(app, "木陰が好き");
            app.PickAt(ScreenOf(cam, "bench-001"));
            yield return Say(app, "このベンチを木へ近づけて");
            app.SendFeedback("accept");
            yield return WaitIdle(app);
            Assert.AreEqual("no_update", app.Research.active_learner_id);
            AssertActiveZero(app);
            Assert.Greater(app.Research.Weight("explicit_retained_delta", "shade_proximity"), 0f);
            Assert.Greater(app.Research.Weight("no_separation", "shade_proximity"), 0f);
            // 後続の曖昧要求: 比較用の重みが混入すれば木の側へ動くが、使用重み0なら最小移動
            app.PickAt(ScreenOf(cam, "bench-002"));
            yield return Say(app, "このベンチを動かして");
            var g = GameObject.Find("Preview_bench-002").transform.position;
            Assert.AreEqual(13f, g.x, 1e-3f);
            Assert.AreEqual(7f, g.z, 1e-3f);
            StringAssert.Contains("使用重み=no_update", string.Join("\n", app.Research.audit_lines));
        }

        [UnityTest]
        public IEnumerator Issue1_ApproachReferencesAndDistinctMessages()
        {
            yield return ServerUp();
            PlazaApp app = null;
            yield return Fresh("explicit_retained_delta", a => app = a);
            var cam = app.viewCamera;
            app.Select(null);
            yield return Say(app, "露店へ近づけて");
            Assert.AreEqual("target_unresolved", app.LastErrorCode);
            StringAssert.Contains("対象を特定できない", app.StatusText);

            app.PickAt(ScreenOf(cam, "bench-002"));
            yield return Say(app, "噴水へ近づけて");
            Assert.AreEqual("unsupported_reference", app.LastErrorCode);
            StringAssert.Contains("未対応の参照物", app.StatusText);
            yield return Say(app, "持ち上げて");
            Assert.AreEqual("unsupported_operation", app.LastErrorCode);
            StringAssert.Contains("未対応の操作", app.StatusText);

            yield return Say(app, "露天へ近づけて");
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            StringAssert.Contains("表記揺れを補正: 露天→露店", app.StatusText);
            StringAssert.Contains("stall-001", app.StatusText);
            app.SendFeedback("reject");
            yield return WaitIdle(app);
            Assert.AreEqual(0, app.CommittedRevision);
        }
    }
}
