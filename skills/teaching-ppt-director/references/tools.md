# 使用随附的计划检查与动画工具

本文是 lesson.py 的基础计划。提取原模板、绑定教学配方、跨页平滑、互动触发及按编号试播请用[内置动画库](effects.md)。

教学设计、提示词和分镜可以直接阅读执行，不用装 Python。需要机器检查或给已有静态课件添加基础动画时，再用脚本。命令在技能目录内运行。Python 3.10 及以上，纯计划检查只用标准库，读写 PPTX 另需 lxml。

~~~sh
python scripts/lesson.py check references/demo.json
python scripts/lesson.py inspect lesson.pptx
python scripts/lesson.py check plan.json --pptx lesson.pptx
python scripts/lesson.py apply plan.json lesson.pptx lesson-animated.pptx
~~~

如果当前环境缺少 lxml，可在项目虚拟环境内用 python -m pip install lxml 安装。用自己的 Python 解释器替代 python。先验证命令成功再把新文件交给用户。

## 如何把课堂活动写成计划

打开[三页虚构示例](demo.json)。它表示“观察裂口 → 判断白点 → 完整复述”，对应[动画编排](motion.md)最后的三页。每段先决定要等到学生做出什么反应，才拆分 steps。示例里的点击数和延时仅供这一段材料试播。计划只给选中的页面写时序，不负责排版、生成图片、视频剪辑或创建原始 PPT。每个要移动的对象必须先放入 PPT，在选择窗格单独命名。对象名不一定等于显示文字。例如把写着“种子变了吗？”的文本框命名为“标题”。

- goals 是本次计划负责的目标列表。slides 按实际页序从 1 起算，隐藏页也计入，可跳过已有动画、媒体和不需修改的页。
- 每页填 page、title、source、task、handoff、questions、steps。title 是自动出现的标题对象名。source 写依据，task 写学生要做的事，handoff 写下一页承接或结尾保留。evidence 是目标名到可观察成果的映射。每个目标至少在一页留下证据。
- questions 可放多题。每题 ask、reveal 分别对应提问和答案对象名。question、answer 是对象上实际出现的文字，why 写判断依据。frame 填答案纸签对象名，需与答案同组、同延时出现，一起退出。跨页揭晓设 answer_page 为后页实际页号，后页也要在计划中。没有提问写空数组。标题有问题也要登记。
- steps 是一组一组的动作。第一组入页自动执行，后面每组各一次点击。字符串简写表示该对象淡入。多个对象同组执行，delay 从本组开始计算，ms 表示时长，均为毫秒。不在计划中也没有动画的对象从入页开始就可见。严防把答案预先印在背景上。
- 可选 transition 为 fade 或 wipe，表示进入当前页的切换。若已有切换，省略这个字段以保留原效果。swaps 为替换关系列表，其中 old 的对象同时退出，new 的对象同时进入。错误情景至少包括错图和错句，正确情景包括正图和正句。
- 复杂的触发器、分支、多段路径、逐字书写、平滑配对和媒体控制交给支持它们的演示软件或效果库。工具写入副本，已有时序或带媒体的目标页会停下，其他页原样保留。不改动原课件，不覆盖输出。

| 动作 | 例子 | 效果 |
|---|---|---|
| fade | {"name":"叶片底签","fx":"fade","ms":350} | 整体淡入 |
| wipe | {"name":"根尖特写","fx":"wipe","direction":"down","ms":740} | 根据图中走向设置擦入，direction 支持 up、right、down、left。省略时沿用原有 left 参数 |
| out | {"name":"旧画面","fx":"out"} | 淡出后隐藏 |
| color | {"name":"重点词","fx":"color","color":"A83120"} | 独立文本框的文字变色 |
| move | {"name":"小花","fx":"move","dx":0.12,"dy":-0.04,"ms":650} | 向右移动页宽的 12%，向上移动页高的 4% |

同页同一对象限一次入场、一次移动、一次退场。需逐步指引时，用多个标记按先后切换或选用扩展库。将一个词独立出来再变色时，要确保所在基线和原文间距不动。

## 验证边界

check 逐条检查登记的问题和目标，不能凭空找到所有漏登的问句。加 --pptx 时会按真实演示顺序解析对象名，核对可读题文与答案、发现无效对象引用。图片文字需肉眼或 OCR 复核。inspect 列出实际页序、普通点击组数、切换、视频标记和顶层对象。它不证明动画已按计划运行，也不保证排版美观、答案正确或音画同步。apply 写入后检查结构、引用和普通点击组数。仍须按[验收与交付](review.md)复查，包括最终放映。
