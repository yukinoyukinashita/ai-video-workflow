# 生成记录：2026-11-28 第一批（LibTV / Z Image Turbo）

- 工具：LibTV 连接器，模型 `z-image`（Z Image Turbo），参数：1K、16:9、count=1
- 费用：非会员账号，首张测试未报额度不足；实际额度消耗平台未返回，**未知**。若后续任务报额度不足，立即停止并报告。
- 项目：LibTV 画布「城市里的候鸟_一面玻璃的代价」（projectId 66b1fb1796b5418bb7e115a7098942df）
- 原图统一存到 `05_Assets/generated_assets/`，文件名 `S01-xx_<模型>_<序号>.png`

## 提示词（原文，便于复现）

### S01-01 玻璃映树（已完成，task 20261128001303222503165 → S01-01_zimage_a.png，1280×720，验收：可用，左侧有一块蓝色交通牌）
Photorealistic architectural photograph, early winter morning. A mid-rise glass office building facade perfectly reflects a row of bare street trees; the reflection is so complete that the real trees and the reflected trees look identical. Low side light, cold blue-grey palette, crisp glass, subtle morning haze. No people, no signage, no logos, no brand marks. Calm, clean, cinematic 16:9 composition, eye-level medium shot.

### S01-02 玻璃里的另一个天空 + 鸟剪影
Photorealistic close-up of a glass curtain wall reflecting a pale winter sky, thin clouds and the dark branches of bare trees; a small bird appears as a soft backlit silhouette mid-flight, heading toward the glass, wings spread. Cold blue-grey palette, shallow depth of field, no people, no text, no logos. 16:9.

### S01-03 透明看穿：室内绿植与室外树影重叠
Photorealistic view through a fully transparent glass wall into an office lobby: a row of green potted plants and a bright corridor are visible; outside, bare trees stand in front of the glass, so indoor and outdoor greenery overlap in the frame. Cold morning light, clean, calm; no people, no text, no logos. 16:9.

### S01-05 C 字形楼全景（虚构化）
Photorealistic oblique aerial architectural photograph at dusk: a mid-rise office building with a C-shaped floor plan, three wings fully clad in glass curtain wall, enclosing a small grove of trees in the courtyard. Warm low sunlight touching the treetops, cold blue-grey glass, city skyline faintly in the background. No people, no signage, no logos, no brand marks. 16:9 cinematic composition.

### S01-07 玻璃上的痕迹 + 红喉歌鸲
Photorealistic macro shot: a faint, cloudy impact mark on a glass window, out of focus in the background; in the foreground a Siberian rubythroat (Calliope calliope) perched on a thin branch — olive-brown upperparts, a white moustache stripe above a brilliant ruby-red throat, small slim body, natural winter light. Calm, restrained, documentary style; no blood, no dead bird, no text. 16:9.

### S01-08 小区树上的留鸟，一只飞向玻璃
Photorealistic residential courtyard in a northern Chinese city in late autumn: a leafless tree with a few small sparrows and a light-vented bulbul perched on branches; in the background a residential building with large glass windows reflecting trees; one small bird in mid-flight toward the glass, its faint reflection visible in the glass. Daylight, cool tones, everyday feel; no people, no text, no logos. 16:9.

### S01-10 手贴点阵贴纸，钢尺量 5 厘米
Photorealistic close-up of a person's hands (no face) pressing a transparent film printed with a regular grid of small white dots onto the outside of a glass window; a steel ruler lies against the glass showing a 5 cm gap between dot centers; daylight, crisp detail, cold blue-grey palette with warm skin tones; no brand, no text other than plain ruler markings. 16:9.

### S01-11a 车站倾斜幕墙上的鸟形点阵（原创示意）
Photorealistic: a large slanted glass canopy outside a modern transport station, its surface covered with a regular pattern of small white dots forming the abstract silhouette of a flock of gulls; early morning light, travelers blurred in the distance; no station name, no logos, no readable text. 16:9.

### S01-11b 桥上玻璃护栏的手绘鸟（原创示意）
Photorealistic: a pedestrian glass bridge railing over a small river, covered with dot-pattern anti-collision stickers decorated with simple hand-painted watercolor birds and short doodles; students' style, cheerful but modest; autumn campus trees in the background; no readable text, no logos. 16:9.

### S01-12a 贴满点阵的玻璃
Photorealistic close-up: an office glass facade fully covered with a dense, regular grid of small white dots (about 5 cm apart), sky and trees still visible between the dots; cold morning light; no text, no logos. 16:9.

### S01-12b 清晨城市天际线，鸟群飞过
Photorealistic wide city skyline at dawn: rows of mid-rise glass office buildings, bare street trees, a flock of small birds flying across the upper right of the frame as dark silhouettes; cold blue-grey palette with a hint of warm light on the horizon; no landmarks, no text, no logos. 16:9.

## 不生成、用别的办法做的镜头

- S01-04 反光炸白：用 S01-01 原图加 ffmpeg 过曝/泛光处理。
- S01-06 俯视示意：代码画图（已完成）。
- S01-09 比例图：代码画图（已完成）。
