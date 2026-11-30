using UnityEngine;

namespace Plaza
{
    /// <summary>広場オブジェクトの識別子と計算用寸法。ルートは地面(y=0)、見た目は子に置く。</summary>
    public class PlazaObject : MonoBehaviour
    {
        public string objectId;
        public string typeId;
        [Tooltip("計算用の寸法[m]。Pythonカタログと一致させる")]
        public Vector3 dimensionsM = Vector3.one;
    }
}
