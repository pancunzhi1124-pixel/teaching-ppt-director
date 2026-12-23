# 内置动画库的调用顺序

## 先决定课堂需要看见什么

制作课件时先完成[整课节奏与情节判断](motion.md)。根据这一刻要发生的变化查找配方。相同题型可以有不同发现过程，不能从标题或页型直接决定动效。需要保留静止的地方允许不绑定。用户明确点名查看或调用某个效果时，直接处理指定编号。

阅读[离线动画库](../assets/ppt-effects/动画效果库.html)或[可检索索引](../assets/ppt-effects/effect-catalog.json)。目录相对 SKILL.md 定位。复制整个技能文件夹即可迁移，不要只复制说明。调用环境能读取文件并运行 Python 时，可直接给课件写入动效。只能聊天的客户端可以利用本页设计点击顺序。

- 1–23 是整套模板，含 28 份参考件和 23 段演示。第 2、11、17、19 组有多个版本，第 22 组偏静态。先取副本，按配方修改指定图层或跨页组合，保留原有对象和时间轴。部分老版生成脚本依赖外部工作台或 ppt-master，取用参考件不需要这些程序。正式授课前替换示例内容。
- 701–760 是可将动作写入现有对象的 60 组教学配方。共 50 组页内、10 组跨页。配方内的图片和底色是示意。成片用本课原画、手绘底签和独立答案图层。勿把示意图标当成正式教材画面。
- 59 个切换参数含方向变体。Windows 用户还可以按[原生接口说明](../assets/ppt-effects/docs/动效扩展/使用说明.md)选用桌面 PowerPoint。150 条对象参数和 169 条转场及旧版参数来自枚举，含占位值和同类选项，不能直接算成独立动画。
- 公开版包含非商业许可资源。使用前核对[来源与许可](../assets/ppt-effects/NOTICE.md)。遇到商用需求，先划清素材范围，选用有相应权利的自有素材与适用工具。

## 初次使用和迁移

命令从技能目录执行。若在课件项目中执行，请把 scripts/effects.py 改成它的实际绝对路径，输入和输出相对当前工作目录。脚本不查找开发者的盘符。先运行 doctor 核对包和环境。未安装 Python 时也能双击离线网页，在效果页获取参考件。

~~~sh
python scripts/effects.py doctor
python scripts/effects.py list 纠正
python scripts/effects.py gallery --effect 712
python scripts/effects.py info --effect 712
python scripts/effects.py sample --effect 712 --out 纠错演示.pptx
python scripts/effects.py info --effect 2
python scripts/effects.py sample --effect 2 --variant 3 --out 玻璃碎片副本.pptx
~~~

使用 Python 3.10 或更高版本。缺少 lxml 时，检索、阅读和复制样例仍然可用，doctor 返回 2。可在当前虚拟环境中运行 python -m pip install -r requirements.txt。需要按上游特定配方额外处理图片时才装 requirements-extras.txt 中的可选库。缺文件时补齐技能目录，不用重做原课件。

## 从试播到绑定

优先用下面的命令在一个空的工作目录中试一次。示例中 --plain 仅针对内置教学参考件，能从样例生成没有动画的练习底稿。工具保留旧文件，输出文件名需未被占用。

~~~sh
python scripts/effects.py sample --effect 712 --plain --out 底稿.pptx
python scripts/effects.py objects 底稿.pptx --page 1
python scripts/effects.py plan --effect 712 --page 1 --out 绑定.json
python scripts/effects.py run 底稿.pptx --plan 绑定.json --out 纠错试播.pptx
~~~

放映时先看见待判断的说法和对应图。第一击撤去原图原句，换上正确图句。第二击给出依据。在已有课件上，先用 objects 核对对象，再把绑定文件右侧改成实际对象名。重名时用 "#17" 这样的形状 ID。对象必须在顶层，需要单独变色的字或单独出现的笔画须先独立成层。若整页只有一张图片，先按任务准备可动素材。

~~~json
[
  {"page":4, "effect":712, "map":{"错图":"未发芽","错句":"判断原句","正图":"长出根","正句":"正确说法","依据":"根尖特写"}},
  {"page":5, "transition":"wipe:r", "ms":600}
]
~~~

按实际页码修改后运行。先查看每个编号的配方，确认入页、点击次数、终态与下页的联系。

~~~sh
python scripts/effects.py objects 原稿.pptx --page 4
python scripts/effects.py run 原稿.pptx --plan 绑定.json --out 动画副本.pptx
python scripts/effects.py transitions
~~~

## 调整与验收

- 同名对象可用 apply 原稿.pptx --page 4 --effect 712 --out 新稿.pptx 直接绑定。只对既有图层修改，不会自动生成插画、问题、答案或视频。
- 点选互动默认点指定对象，翻页笔场景在 plan 或 apply 中指定 --click-only。若直接编辑绑定文件，设置 "clickOnly": true。页内速度可用 --speed 1.2 调快。先验一次真实点击，不改变学生思考时间。
- 741–750 的 page 指两页中的第一页。748–750 在两页配对同物，名称不同时按页写 maps 数组。例如 749 可以用 [{"page":3,"effect":749,"maps":[{"船":"近船"},{"船":"远船"}]}]。单独写 transition 时 page 指进入的目标页。平滑配对同时写入淡化回退。
- 对已有视频、触发器或其他动画的页面，先核对原时序与媒体关系。不要盲目覆盖。对象有歧义、已绑定或页码错误时，修正计划再重试。模板原样复制、动画成功写入、结构检查通过、实际设备放映通过分别记录。
- 最后验收初态、每次操作、答案显隐、下页承接和音视频播放。不同版本的 PowerPoint、WPS 与 LibreOffice 表现可能不同。网页是模拟，最终结果以目标设备放映为准。
- [基础计划检查与写入](tools.md)用 lesson.py 的 steps 格式。本页的 effects.py 读取任务数组，两个入口各自保留。
