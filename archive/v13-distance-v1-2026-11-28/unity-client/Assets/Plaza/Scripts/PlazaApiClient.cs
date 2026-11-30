using System;
using System.Collections;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

namespace Plaza
{
    /// <summary>Python バックエンドへの localhost HTTP/JSON クライアント。</summary>
    public class PlazaApiClient
    {
        public string baseUrl;
        public int timeoutSeconds = 90;   // 実LLMの再試行中に画面だけ先に諦めると、サーバの提示中の案とずれるため長めにする

        public PlazaApiClient(string baseUrl) { this.baseUrl = baseUrl.TrimEnd('/'); }

        public UnityWebRequest BuildRequest(string method, string path, object body)
        {
            var req = new UnityWebRequest(baseUrl + path, method);
            if (body != null)
            {
                req.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(JsonUtility.ToJson(body)));
                req.SetRequestHeader("Content-Type", "application/json; charset=utf-8");
            }
            req.downloadHandler = new DownloadHandlerBuffer();
            req.timeout = timeoutSeconds;
            return req;
        }

        /// <summary>HTTPエラーでも本文がJSONなら返す。接続失敗・タイムアウトは error 文字列で返す。</summary>
        public IEnumerator Send<T>(string method, string path, object body, Action<T, string> done)
        {
            using (var req = BuildRequest(method, path, body))
            {
                yield return req.SendWebRequest();
                Complete(req, done);
            }
        }

        public static void Complete<T>(UnityWebRequest req, Action<T, string> done)
        {
            if (req.result == UnityWebRequest.Result.ConnectionError)
            {
                done(default, "接続失敗: " + req.error);
                return;
            }
            var text = req.downloadHandler?.text;
            if (string.IsNullOrEmpty(text))
            {
                done(default, $"空の応答 (HTTP {req.responseCode}) {req.error}");
                return;
            }
            try { done(JsonUtility.FromJson<T>(text), null); }
            catch (Exception e) { done(default, "応答の解析失敗: " + e.Message); }
        }

        public static string NewRequestId() => "u-" + Guid.NewGuid().ToString("N").Substring(0, 12);
    }
}
