---
name: standards-driven-acceptance
description: 使用项目已选定的一个标准及其版本规划、执行和审查软件交付验收。用于确定标准专用交付物、指导产出或取证、检查格式和内容并作出范围明确的放行判断。
---

# 标准驱动的交付验收

**交付验收是围绕证据做放行决定的过程。** 测试是证据的主要来源，代码审查、形式化证明、第三方报告和目标环境确认也可以提供证据。最终还要回答两个问题：**交付出去的是否就是验过的那个版本，以及谁依据什么决定放行。**

采用测试驱动开发时，按 [TDD 与正式放行取证](references/tdd-ci.md)衔接红灯、绿灯和重构。候选定版后，为拟用于放行的 CI 检查先批准、再冻结、后执行，按义务审查每次运行可以复用的证据。

1. **加载项目的一个验收标准。** 从客户约定或项目验收基线确认标准、版本、声明范围、候选和目标环境。在[配置目录](profiles/README.md)选择匹配的一份配置。FAA 项目还须在冻结前独立批准[软件等级和适用目标](references/assurance-level.md)，正式放行核对到对应证据。首次选定并记录，后续变更沿用仍适用的项目基线。规范性引用按所选标准的适用条款处理。存在多个未决候选时，记录缺少的选择依据。可先查看原件和候选信息。以 SHA-256 标识候选时，按[候选字节校验](references/deliverable-plan.md#候选字节校验)运行脚本核对格式和实际字节，并把结果传给规划和审查。
2. **列明要交什么、怎样取得。** 读取所选配置的「专用交付物」和「生成与留存」，查阅适用原文。按[交付物清单约定](references/deliverable-plan.md)落实每项的用途、依据、必需程度、产出或获取步骤、原生格式、位置和质量判据。依据来源可能是标准、项目或 Skill。已有同等项目记录时直接引用。
3. **选择方法并冻结。** [从适用原文、项目承诺和实际部署独立反查并批准义务及关键状态](references/release-scope.md)。逐项映射到本轮验证、原件复用或有据的排除。按[验证方法约定](references/verification-methods.md#选择并冻结)选取证方法、原件和完成条件。采用 [AI 界面评审](references/verification-methods.md#ai-界面评审)时，先固定错误分支，再核对实际画面与同次恢复记录。采用[模型覆盖](references/model-coverage.md)时，在执行前批准模型、覆盖分母及排除依据，并从模型生成必验项。[冻结每项义务的承诺范围、证据门槛和计划覆盖](references/evidence-sufficiency.md#冻结计划前)，为承诺的业务结果[冻结实际观察、判据和原件来源](references/release-quality.md#实际观察的冻结与索引)，核对关键错误发生时是否会改变检查判定。保留冻结版及待补项。
   发现必验义务或计划设计缺口时，阻断送批准与冻结，按[冻结前整改指令](references/evidence-sufficiency.md#冻结前整改指令)输出依据、精确位置和核对条件。自动编辑草案前核对独立批准的登记位置。冻结前须运行[正式冻结前校验器](references/evidence-sufficiency.md#正式冻结前校验)，核对独立批准的版本、范围、检查及[原始证据](references/prefreeze-evidence.md)，同一版材料校验成功后办理冻结。
4. **确定复用范围并取证。** 先按[证据复用与复验约定](references/evidence-reuse.md)逐项判断现有原件能支持哪些结论。跨候选复用须有[该条件的独立授权及可核验影响证据](references/evidence-reuse.md#正式放行的跨候选复用)，并保留原执行身份。多文件候选还须核对[完整清单及数据例外](references/evidence-reuse.md#多文件回执候选)。只补录或修正送审材料时，核对差异和原始证据后复用。缺口需要重新取证时，执行受影响项及必要回归，保留实际输入、工具或角色、候选、环境和[方法所需证据](references/verification-methods.md#各方法的取证要求)。每轮按[取证决策规则](references/verification-methods.md#加测换方法与结束)记录加测、换方法、结束或阻断的依据。换方法前[固定验证条件和证据精度](references/evidence-reuse.md#换方法前固定验证条件)。送审时按[实际证据索引约定](references/deliverable-plan.md#送审时建立实际证据索引)把冻结断言与同次运行的可复算原件及精确位置关联起来。正式复验随同一索引提交独立批准、冻结和指令原件的受控引用及校验结果。
5. **独立审查。** 从原始依据反查义务清单，再核对索引、原件、身份和来源。按[证据推理充分性规约](references/evidence-sufficiency.md#逐项复核)核对实际证据覆盖是否达到每项义务批准的证据门槛，处理影响必验结论的[矛盾证据](references/evidence-sufficiency.md#证据相互矛盾时)。按[失败归因门槛](references/assessment-record.md#失败归因)分别核对测试流程、产品行为与代码致因。每次正式放行用 `--for-release` 核对独立批准的义务、关键状态及[各条件的获准运行与事前冻结](references/release-scope.md#每个放行条件的运行绑定)，再[按独立质量合同复算原始证据并核对实际部署文件](references/release-quality.md)。有缺口时阻断。放行校验成功后，启动器只使用核对过的制品和配置快照，实际授权独立记录。
6. **复审并关闭缺口。** 按[整改指令定位约定](references/assessment-record.md#整改指令的定位)写清文件、字段及动作。正式复验先运行[整改格式预检](references/execution-gate.md#整改格式预检)，通过后再送批准；执行前按[执行门槛](references/execution-gate.md)核对独立批准、冻结、对象及窗口。待批准的动作只可预检。按[复验记录约定](references/assessment-record.md#复验与关闭)关联初审、补证、修复及复验。关闭原始运行的行为发现或[配置支持的覆盖与过程发现](references/assessment-record.md#覆盖缺证和迟批的关闭校验)时，用 `--retest-for` 指定初审文件并提交对应的结构化关闭证据。按当前候选重新执行放行校验，未解决的必验缺口继续阻断。

没有对应配置时，按已选标准版本的适用原文制作本次交付物清单，标明本次映射。关键条款、格式或来源无法核实时，将受影响项标为证据不足。
