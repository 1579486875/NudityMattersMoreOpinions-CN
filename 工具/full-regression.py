#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""full-regression.py · 一键跑完本仓库的所有闸门（收工前必跑）。

## 为什么

到目前为止各个检查是**散着跑**的：`final-check` / `tool-health` / `verify_patch` /
`count-numbers` / `docstats` / `static-audit` …… 每次都得记住「跑了哪些、漏了哪个」。
而「漏跑一个」这件事本轮已经发生过 —— 这就是为什么要一键化。

## 设计

脚本**自适应**：按自己所在仓库有哪些工具，跑哪些闸门。同一份代码放进两个仓库都能用。

判据只有一条：**任何一个闸门 exit 非 0 → 整体 exit 1**。
"""
import os, sys, glob, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PY = sys.executable

# (显示名, 脚本相对路径, 额外参数, 是否收工必跑)
GATES = {
    # ── NMM 汉化 ──
    'NudityMattersMoreOpinions-CN': [
        ('版本/结构/部署一致性', '工具/final-check.py', [], True),
        # 2026-11-16 加：上一轮修过「About 1.5.4 / DLL 1.5.1」，再往前 R364 修过
        # 「部署 About 停在 1.5.1」—— 同一个错犯过两次，改成闸门。
        # 查五处（About / 两个 DLL / 两处源码）与两个部署环境。
        ('版本号一致性（五处+两环境）', '工具/check-version-consistency.py', [], True),
        ('工具自身健康度', '工具/tool-health.py', [], True),
        ('汉化补丁完好性', '工具/verify_patch.py', [], True),
        # 2026-11-16 加：两个 DLL 的「是不是中文环境」判据镜像成 Python，跑 25 格场景表。
        # 旧版兜底 `return true` 会把俄语/日语/德语玩家也判成中文（判决见 文档/语言判定-8场景.md）。
        ('语言判定判据表', '工具/audit-lang-detect.py', [], True),
        # 2026-11-17 加（本轮独立复审）：模板 §B.12 明说「loadErrors 从不写进 Player.log」，
        # 所以「键的 defName 找不到 / 同一文件里重复」这类问题**只能静态对账**。
        # ⚠ 第一版漏扫了原版与 DLC 的 `Data\`，把三个原版 JobDef 误报成悬空键 —— 已修。
        ('DefInjected 键悬空/重复', '工具/check-definjected-keys.py', [], True),
        # 2026-11-17 本轮加：模板 §B.17.4「两份同名语言目录只同步了一半」。
        # 反编译 1.7.5011.24 的 Verse.LoadedLanguage 实证：
        #   AllDirectories 先试 folderName（= Prefs.langFolderName = "ChineseSimplified (简体中文)"），
        #   目录存在就 `continue`，**永不回退** legacyFolderName；不存在才试 legacy。
        # 所以本机只加载带括号那套，不带括号那套是死副本 —— 只改一份 = 改了没效果，
        # 而且「逐文件 hash 核对」对比的也是那份没改的，照样过。
        ('语言目录对一致性（B.17.4）', '工具/check-dup-langdirs.py', [], True),
        # 2026-11-17 加：占位符对账（英文原文 ↔ 中文译文）。判据分三档：
        # 中文多出 → ❌；英文有中文没有 → ⚠（可能是刻意改写）；相等 → ✅。
        # 合并版没装时安静跳过（1.6 环境下本来就没有英文原文可对）。
        ('占位符对账', '工具/check-placeholders.py', [], True),
        ('数字权威统计', '工具/count-numbers.py', [], False),
        ('部署目录同步（dry-run）', '工具/sync-deploy.py', [], True),
        # ⚠ 2026-12-04 加（R16 发现的盲区）：上面那条 sync-deploy.py **只管**
        #   About/Assemblies/LoadFolders.xml/三份发布文档，**完全不管 Languages/**；
        #   语言目录归 sync-deploy-all.py（它按三棵树比对，其中第三棵就是 v1.7\Languages\）。
        #   但 full-regression 之前**从没调过它** —— 于是「v1.7\ 下的文件是否同步到部署目录」
        #   这件事只由 check-deploy-parity.py 事后发现，而 sync-deploy.py 会报「0 差异」，
        #   两边结论打架。实测这次就是：20 个已删残留 + 2 个旧版文件躺在 1.6 副本里，
        #   sync-deploy 说没事，parity 才抓出来。
        ('部署语言树同步（dry-run）', '工具/sync-deploy-all.py', [], True),
        # 2026-11-16 加（审查 D-01）：上面那条只查 1.7 的 6 个文件。
        # 本条查**每个**部署目标的**全部**发布文件，双向比对 —— 1.6 引擎副本
        # 长期落在 v1.4.23（缺 105 / 旧 9 / 多余 49）就是这条抓出来的。
        ('双环境部署一致性', '工具/check-deploy-parity.py', [], True),
        # 2026-11-17 本轮加：全仓库 .py 的语法与编译告警。
        # 起因：`verify-patches.py` / `audit-toggle-wiring.py` / `update-template-1818.py`
        # 三个脚本的 docstring 里写了单个反斜杠 + 非法转义字符（Windows 路径、Markdown 反引号），
        # 每次运行先打一条 SyntaxWarning。不影响功能，但污染闸门输出，且 Python 3.12+ 逐步收紧。
        ('Python 语法（全仓库）', '工具/check-py-syntax.py', [], True),
        # 2026-11-17 本轮加：《边缘世界本地化翻译提示词》第七步 ——
        # 译文里的英文半角双引号必须换成全角 “ ”。424k 个文本节点里漏一个肉眼查不出来，
        # 它不报错、不影响加载，只有玩家读到那句时才看得出别扭。
        # 只扫中文目录；值里含代码 / XML 属性片段的按白名单放行（半角在那里是语法的一部分）。
        # 2026-11-17 本轮加：OwnInjections 的 5,214 条键，defName 必须在**独立版**的
        # Def 集合里存在。它是 legacy 通道，只在装了 1.5/1.6 独立版 NMM 时才启用，
        # 键找不到会走 skipDef++ 静默跳过 —— 不进 loadErrors、日志里一个字都没有。
        ('OwnInjections 目标可达性', '工具/check-owninjections-targets.py', [], True),
        # 2026-11-19 本轮加：模板 §B.13「整列表注入：条数写少一条，就静默丢一条」。
        # 反编译 Verse.DefInjectionPackage：TryAddFullListInjection → CheckErrors
        # 只查「key 含点 / 不重复 / 不同时替换整表与单项」，**完全不检查列表长度**
        # ⇒ 译文少一条 = 直接丢掉末尾几条，日志里没有任何提示。
        # 原来的 check-owninjections-targets.py 只查「键指向的 defName 存不存在」，
        # 不查条数 —— 这条静默丢失路径一直没人守。
        # 实测（2026-11-19）：5,214 个容器全部与原文等长，译少于原 0 条。
        ('OwnInjections 整列表条数', '工具/check-list-injection-length.py', [], True),
        # 2026-11-17 本轮加：根目录 DefInjected 的 11,283 条键，在 **1.6 环境**下是否可达。
        # check-definjected-keys.py 用的是单一全库索引（1.7 的 Data+Mods+工坊），
        # 对 1.6 过宽：某个 def 只在「1.7 才有的模组」里时，全库会认为找到了，
        # 而 1.6 那边那个模组根本不在场 —— 键悬空、只进 loadErrors、日志里一个字都没有。
        # LoadFolders 的 <v1.6><li>/</li></v1.6> 让根目录对 1.6 负全责（模板 §B.18.4）。
        ('1.6 根目录 DefInjected', '工具/check-definjected-1.6.py', [], True),
        ('译文引号风格（全角）', '工具/check-quote-style.py', [], True),
        ('三份文档一致性', '工具/doc-consistency.py', [], True),
    ],
    # ── LocalFixes ──
    'GNH-LocalFixes': [
        ('开关表一致性', '工具/verify-toggles.py', [], True),
        ('编号审计', '工具/audit-numbering.py', [], True),
        ('分组排序', '工具/check-group-order.py', [], True),
        ('默认关闭表', '工具/check-default-off.py', [], True),
        ('语言文件编号', '工具/check-lang-numbers.py', [], True),
        ('XML 分组', '工具/check-xml-group.py', [], True),
        ('About 速览', '工具/check-about-list.py', [], True),
        ('注释覆盖', '工具/audit-comments.py', [], True),
        ('补丁执行结果', '工具/verify-patches.py', [], True),
        ('success=Always 覆盖', '工具/audit_success_always.py', [], True),
        ('类型引用', '工具/audit-type-refs.py', [], True),
        ('新修项', '工具/check-newfix.py', [], True),
        ('语言键（R22）', '工具/verify-r22-langkeys.py', [], True),
        ('迁移（R5）', '工具/verify-r5-migration.py', [], True),
        ('静态审计', '工具/static-audit.py', [], True),
        ('工具自身健康度', '工具/tool-health.py', [], True),
        ('文档数字对账', '工具/docstats.py', ['--check'], True),
    ],
}

name = os.path.basename(REPO)
gates = GATES.get(name)
if gates is None:
    print(f"⚠ 不认识这个仓库：{name}")
    print(f"   已知：{list(GATES)}")
    sys.exit(2)

print(f"{'='*78}")
print(f"全量回归：{name}   共 {len(gates)} 个闸门")
print(f"{'='*78}\n")

passed, failed, skipped = [], [], []
for label, rel, args, must in gates:
    p = os.path.join(REPO, rel)
    if not os.path.exists(p):
        print(f"  ⏭  {label:<24} 缺脚本 {rel}")
        skipped.append(label)
        continue
    r = subprocess.run([PY, p] + args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', cwd=REPO)
    ok = r.returncode == 0
    mark = '✅' if ok else '❌'
    tail = ''
    if not ok:
        lines = [l for l in (r.stdout or '').split('\n') + (r.stderr or '').split('\n') if l.strip()]
        tail = ('  ← ' + lines[-1][:56]) if lines else ''
    print(f"  {mark} {label:<24} exit={r.returncode}{tail}")
    (passed if ok else failed).append(label)

print(f"\n{'='*78}")
print(f"通过 {len(passed)} / 失败 {len(failed)} / 跳过 {len(skipped)}")
if failed:
    print("\n失败清单：")
    for x in failed:
        print(f"   - {x}")
    sys.exit(1)
if skipped:
    print("\n跳过清单（缺脚本）：")
    for x in skipped:
        print(f"   - {x}")
print("\n✅ 全量回归通过")
sys.exit(0)
