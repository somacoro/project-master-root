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
    /// 案A（explicit_net_delta）の Unity デモ: 木陰が好き → 近づける → 離す → 近づける（同じ配置に戻る往復）。
    /// 使用中の案A の重みは1回目の近づけた後と同じ、比較専用の既定方式は2倍になることを PlazaApp 経由で確認。
    /// サーバ未起動なら失敗。
    /// </summary>
    public class PlazaNetDeltaDemoTest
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

        static IEnumerator SayAccept(PlazaApp app, string text)
        {
            app.Utterance = text;
            app.ProposeUtterance();
            yield return WaitIdle(app);
            if (app.CurrentPhase == PlazaApp.Phase.Preview)
            {
                app.SendFeedback("accept");
                yield return WaitIdle(app);
            }
        }

        [UnityTest]
        public IEnumerator RoundTripDoesNotAmplifyActiveNetWeight()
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
            app.LearnerChoice = "explicit_net_delta";
            app.StartSession();
            yield return WaitIdle(app);
            Assert.AreEqual("explicit_net_delta", app.Research.active_learner_id);
            var cam = app.viewCamera;
            var po = PlazaSceneIO.FindObjects()["bench-001"];
            app.PickAt(cam.WorldToScreenPoint(po.transform.position + Vector3.up * 0.5f));
            Assert.AreEqual("bench-001", app.SelectedId);

            yield return SayAccept(app, "木陰が好き");
            yield return SayAccept(app, "このベンチを木へ近づけて");
            float w1 = app.Research.Weight("explicit_net_delta", "shade_proximity");
            float x1 = PlazaSceneIO.FindObjects()["bench-001"].transform.position.x;
            Assert.Greater(w1, 0f);
            yield return SayAccept(app, "このベンチを木から離して");
            yield return SayAccept(app, "このベンチを木へ近づけて");
            Assert.AreEqual(3, app.CommittedRevision, app.StatusText);
            Assert.AreEqual(x1, PlazaSceneIO.FindObjects()["bench-001"].transform.position.x, 1e-3f);   // 同じ配置
            float wNet = app.Research.Weight("explicit_net_delta", "shade_proximity");
            float wOld = app.Research.Weight("explicit_retained_delta", "shade_proximity");
            Assert.AreEqual(w1, wNet, 1e-5f, "net weight must not grow with the round trip");
            Assert.AreEqual(2f * w1, wOld, 1e-4f, "existing method (comparison only) doubles");
            foreach (var w in app.Research.active_weights)
                if (w.feature_id == "shade_proximity") Assert.AreEqual(wNet, w.value, 1e-6f);
            StringAssert.Contains("accumulated", string.Join("\n", app.Research.audit_lines));
            Debug.Log($"[PlazaNetDelta] w1={w1:0.0000} net={wNet:0.0000} existing={wOld:0.0000}");
        }
    }
}
