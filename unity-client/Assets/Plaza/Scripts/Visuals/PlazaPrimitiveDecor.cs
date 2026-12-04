using UnityEngine;

namespace Plaza.Visuals
{
    /// <summary>
    /// 1 つの広場オブジェクトのルート直下に置く、表示専用の装飾のまとまり（"PrimitiveVisual"）。
    /// Collider・PlazaObject・Rigidbody を持たず、選択・物理・研究処理に参加しない。
    /// 表示の切替は Renderer.enabled だけを操作し、GameObject の有効状態・Collider には触れない。
    /// プレビュー（PlazaApp が確定物体を Instantiate したゴースト）にもこのまとまりが複製されるので、
    /// ここでは何も生成しない（生成は PlazaPrimitiveVisuals が確定物体に対して一度だけ行う）。
    /// </summary>
    [DisallowMultipleComponent]
    public class PlazaPrimitiveDecor : MonoBehaviour
    {
        [Tooltip("従来の見た目（Visual・FrontMarker など、この装飾のまとまりの外にあるルート配下の Renderer）")]
        [SerializeField] Renderer[] legacyRenderers = new Renderer[0];
        [Tooltip("生成時点の従来 Renderer の enabled（従来表示へ戻すときに復元する）")]
        [SerializeField] bool[] legacyEnabled = new bool[0];
        [Tooltip("新表示の Renderer（このまとまりの子）")]
        [SerializeField] Renderer[] decorRenderers = new Renderer[0];
        [SerializeField] string typeId = "";

        public string TypeId => typeId;
        public Renderer[] LegacyRenderers => legacyRenderers;
        public Renderer[] DecorRenderers => decorRenderers;

        internal void Init(string type, Renderer[] legacy, Renderer[] decor)
        {
            typeId = type;
            legacyRenderers = legacy;
            legacyEnabled = new bool[legacy.Length];
            for (int i = 0; i < legacy.Length; i++) legacyEnabled[i] = legacy[i] != null && legacy[i].enabled;
            decorRenderers = decor;
        }

        /// <summary>表示モードを反映する。色・マテリアルは変えない（選択色・プレビュー色を保つ）。</summary>
        public void Apply(PlazaVisualMode mode)
        {
            bool primitive = mode == PlazaVisualMode.Primitive;
            for (int i = 0; i < legacyRenderers.Length; i++)
                if (legacyRenderers[i] != null) legacyRenderers[i].enabled = !primitive && legacyEnabled[i];
            foreach (var r in decorRenderers)
                if (r != null) r.enabled = primitive;
        }
    }
}
