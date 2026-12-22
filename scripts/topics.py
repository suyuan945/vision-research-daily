"""Shared research taxonomy for collection, article matching and paper browsing."""
import re

PROXY_TOPIC = "几何引导多视角视频"
# Specific video-related signals, not generic proxy/network/noise terminology.
PROXY_PATTERN = (
    r"\b(?:multi[- ]?view|cross[- ]view|synchroni[sz]ed) (?:video (?:generation|diffusion|synthesis|restoration|repair|editing)|video-to-video)"
    r"|\b(?:geometry|geometric|3d|4d|depth|mesh|point[- ]cloud|gaussian|proxy)[- ](?:guided|conditioned|controlled) video"
    r"|\b(?:3d|4d|geometry|geometric|dynamic) (?:geometry )?prox(?:y|ies)\b.{0,100}\b(?:video|diffusion)\b"
    r"|\b(?:video|diffusion)\b.{0,100}\b(?:3d|4d|geometry|geometric|dynamic) (?:geometry )?prox(?:y|ies)\b"
    r"|\b(?:shared|correlated|synchronized|world[- ]equivariant) (?:3d|4d) (?:gaussian )?noise\b"
    r"|\b(?:3d|4d) (?:gaussian )?noise (?:field|sharing)\b"
    r"|\b(?:mesh|point[- ]cloud|gaussian|depth) (?:conditioned|guided) video"
    r"|\bworld[- ]equivariant diffusion\b|\bgeometry[- ]guided video reshooting\b"
    r"|多视(?:角|图)视频(?:生成|修复|扩散|合成)|几何(?:引导|约束|条件)视频|共享\s*(?:3D|4D)\s*(?:Noise|噪声)"
)

TOPICS = {
    PROXY_TOPIC: PROXY_PATTERN,
    "视频生成": r"video (?:generation|diffusion|synthesis)|text.to.video|image.to.video|视频生成|生成视频|文生视频|图生视频",
    "世界模型": r"world[- ]models?|world generation|世界模型|世界生成|interactive environments?",
    "可控生成": r"controll?able (?:generation|diffusion|video|image)|controlled (?:generation|video)|camera.(?:conditioned|controlled)|motion.control|video editing|image editing|controlnet|可控生成|可控视频|相机控制|相机可控|视频编辑|图像编辑",
    "图像生成": r"image (?:generation|synthesis)|text.to.image|图像生成|文生图",
    "动态重建": (
        r"\b4dgs\b|\b4d[- ]+(?:(?:(?:scene|object) )?reconstruction|gaussian splatting)\b"
        r"|dynamic (?:gaussian splatting|(?:(?:scenes?|objects?|3d) )?reconstruction|(?:novel[- ]view|view) synthesis|bundle adjustment)"
        r"|bundle adjustment.{0,65}dynamic scenes?"
        r"|reconstruct(?:s|ing|ion of)? dynamic (?:scenes?|objects?)"
        r"|动态(?:场景|物体|三维)?重建|动态高斯|4D重建"
    ),
    "4D 重建": (
        r"\b4dgs\b|\b4d[- ]+(?:(?:(?:scene|object) )?reconstruction|gaussian splatting)\b"
        r"|spatio[- ]?temporal (?:(?:scene|object|3d) )?reconstruction|4D\s*(?:(?:场景|物体)?重建|高斯)|四维重建"
    ),
    "4D 生成": (
        r"\b4d[- ]+(?:(?:scene|object|asset) )?(?:generation|synthesis)\b"
        r"|\b(?:text|image|video|3d)[- ]to[- ]4d\b"
        r"|animated 3d (?:asset|object|scene) (?:generation|synthesis)|4D\s*(?:场景|物体|资产)?生成|四维生成"
    ),
    "高斯渲染": r"\b3dgs\b|gaussian splatting|splatting|radiance fields?|高斯泼溅|高斯溅射|高斯渲染|辐射场",
    "三维几何": r"multi[- ]?(?:view|camera)|camera (?:pose|models?|calibration)|\bslam\b|structure.from.motion|(?:novel[- ]view|view) synthesis|(?:3d|three.dimensional|geometric) reconstruction|depth (?:estimation|completion)|scene geometry|point clouds?|mesh(?:es)?|多视角|多视图|三维重建|深度估计|新视角合成",
    "几何基础模型": r"geometry foundation model|visual geometry foundation|\bvggt\b|\bdust3r\b|\bmast3r\b|map.?anything|depth.anything|feed[- ]?forward.{0,28}3d reconstruction|几何基础模型",
    "多模态 / 具身视觉": r"vision.language|visual.language|embodied|\bvla\b|视觉语言|具身|多模态视觉",
}

# Each family gets its own newest candidates; a high-volume field cannot crowd out the others.
ARXIV_QUERIES = {
    PROXY_TOPIC: (
        'all:"multi-view video generation" OR all:"multiview video generation" '
        'OR all:"multi-view video restoration" OR all:"multiview video restoration" OR all:"multi-view video repair" OR all:"multi-view video diffusion" '
        'OR all:"synchronized video generation" OR all:"world-equivariant diffusion" '
        'OR all:"geometry-guided video" OR all:"geometry-conditioned video" '
        'OR all:"depth-conditioned video" OR all:"proxy-conditioned video" '
        'OR all:"shared 4D noise" OR all:"4D noise field" '
        'OR ((all:"3D proxy" OR all:"4D proxy" OR all:"geometry proxy" OR all:"mesh-conditioned" '
        'OR all:"point cloud conditioned" OR all:"Gaussian conditioned") AND (all:video OR all:diffusion))'
    ),
    "视频生成": 'all:"video generation" OR all:"video diffusion" OR all:"text-to-video" OR all:"image-to-video"',
    "世界模型": 'all:"world model" OR all:"world models" OR all:"world generation"',
    "可控与图像生成": 'all:"controllable generation" OR all:"controllable video" OR all:"video editing" OR all:"image editing" OR all:"text-to-image" OR all:"camera-controlled"',
    "动态与4D重建": (
        'all:"dynamic reconstruction" OR all:"dynamic scene reconstruction" OR all:"dynamic object reconstruction" '
        'OR all:"dynamic novel view synthesis" OR all:"dynamic view synthesis" OR all:"dynamic bundle adjustment" '
        'OR (ti:"bundle adjustment" AND ti:"dynamic scenes") OR all:"4D reconstruction" '
        'OR all:"4D scene reconstruction" OR all:"4D object reconstruction" OR all:"spatiotemporal reconstruction" '
        'OR all:"4D Gaussian Splatting" OR all:"4DGS" OR all:"dynamic Gaussian Splatting"'
    ),
    "4D 生成": (
        'all:"4D generation" OR all:"4D synthesis" OR all:"4D scene generation" OR all:"4D object generation" '
        'OR all:"4D asset generation" OR all:"text-to-4D" OR all:"image-to-4D" OR all:"video-to-4D" '
        'OR all:"3D-to-4D" OR all:"animated 3D asset generation" OR all:"animated 3D object generation"'
    ),
    "三维与具身视觉": 'all:"gaussian splatting" OR all:"3D reconstruction" OR all:"geometry foundation" OR all:"VGGT" OR all:"vision-language-action"',
}

def classify(text):
    return [label for label, pattern in TOPICS.items() if re.search(pattern, text, re.I)]

