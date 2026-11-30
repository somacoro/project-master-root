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
    /// Unity 入力から実LLM解釈器・履歴LLMへの接続確認（少数呼び出し）。環境変数 PLAZA_EXPECT_LLM=1 のときだけ実行。
    /// 未設定時は Ignore になる（＝このテストは未実施であり、成功扱いしない）。サーバは --api-profile で起動する。
    /// </summary>
    public class PlazaLLMConnectivityTest
    {
        static readonly string Url = Environment.GetEnvironmentVariable("PLAZA_SERVER_URL") ?? "http://127.0.0.1:8765";

        static IEnumerator WaitIdle(PlazaApp app)
        {
            float t = 0;
            yield return null;
            while (app.Busy && t < 60f) { t += Time.unscaledDeltaTime; yield return null; }
            Assert.IsFalse(app.Busy, "timeout: " + app.StatusText);
            yield return null;
        }

        [UnityTest]
        public IEnumerator UnityInputReachesRealLLM()
        {
            if (Environment.GetEnvironmentVariable("PLAZA_EXPECT_LLM") != "1")
                Assert.Ignore("PLAZA_EXPECT_LLM 未設定: 実LLM接続確認は未実施（成功扱いしない）");
            yield return SceneManager.LoadSceneAsync("PlazaMVP");
            yield return null;
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            app.SetServerUrl(Url);
            app.ResetAndStart("history_llm", "explicit_retained_delta");
            yield return null; yield return null;
            app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            yield return WaitIdle(app);
            Assert.IsNotNull(app.SessionId, app.StatusText);
            StringAssert.StartsWith("llm:", app.Research.interpreter_id, "実LLM解釈器で起動していない");
            var cam = app.viewCamera;
            app.Utterance = "木の近くが好き";
            app.ProposeUtterance();
            yield return WaitIdle(app);
            Assert.AreEqual("knowledge_recorded", app.LastResponseStatus, app.StatusText);
            var po = PlazaSceneIO.FindObjects()["bench-002"];
            app.PickAt(cam.WorldToScreenPoint(po.transform.position + Vector3.up * 0.5f));
            app.Utterance = "このベンチをいい感じに置いて";
            app.ProposeUtterance();
            yield return WaitIdle(app);
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            Assert.AreEqual("history_llm", app.LastProposal.selection_condition);
            app.Utterance = "やっぱりやめて";
            app.ProposeUtterance();
            yield return WaitIdle(app);
            Assert.AreEqual("withdrawn", app.LastResponseStatus, app.StatusText);
            Debug.Log("[PlazaLLM] interpreter=" + app.Research.interpreter_id + " status=" + app.StatusText);
        }
    }
}
