#!/usr/bin/env python3
"""第三十六轮 C 搜索移植第二阶段接入层（ctypes）。

cengine.Engine 与 engine_v516r.Engine 接口同构（构造 kwargs、best_move、
last_stats），可直接作为验明正身运行器的引擎臂：搜索/qsearch/TT/
根选着全在 C（csearch.c，常驻棋盘+eval_c.c），开局库仍走 Python
（BOOK 构建在 engine_v516r，时机与 Python best_move 一致：清表 →
合法着 → 查书 → 搜索）。棋盘工具函数（parse_fen/legal_moves/
in_check/to_fen/evaluate/move_to_uci/uci_to_move）转引
engine_v516r——语义与 C 侧已经等价门对拍，运行器用它们做棋局
管理与日志，不影响臂本身的选着。

构建：gcc -O3 -shared -fPIC csearch.c eval_c.c → _csearch.so
（csearch.c 内部 #include cboard.c）。构建哈希由清单
extra_files_sha256 验明正身（见 gen_manifest_r36_c.py）。
"""
import ctypes, json, os, subprocess, time

import engine_v516r as _py

BASE = os.path.dirname(os.path.abspath(__file__))
_PIECES = 'RNBAKCP' + 'rnbakcp'
_CODE = {p: i for i, p in enumerate(_PIECES)}

parse_fen = _py.parse_fen
to_fen = _py.to_fen
legal_moves = _py.legal_moves
in_check = _py.in_check
evaluate = _py.evaluate
move_to_uci = _py.move_to_uci
uci_to_move = _py.uci_to_move
START_FEN = _py.START_FEN

_lib = None


def _load():
    global _lib
    if _lib is not None:
        return _lib
    so = os.path.join(BASE, '_csearch.so')
    srcs = [os.path.join(BASE, s) for s in
            ('csearch.c', 'cboard.c', 'eval_c.c', 'nnue.c', 'eval_tables.h',
             'zobrist_tables.h')]
    if not os.path.exists(so) or \
            os.path.getmtime(so) < max(os.path.getmtime(s) for s in srcs):
        subprocess.run(['gcc', '-O3', '-shared', '-fPIC', '-o', so,
                        os.path.join(BASE, 'csearch.c'),
                        os.path.join(BASE, 'eval_c.c'),
                        '-I', BASE], check=True)
    lib = ctypes.CDLL(so)
    lib.cs_root.restype = ctypes.c_int
    lib.cs_root.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int,
                            ctypes.c_double, ctypes.c_int,
                            ctypes.c_longlong] + \
                           [ctypes.POINTER(ctypes.c_int)] + \
                           [ctypes.POINTER(ctypes.c_int)] + \
                           [ctypes.POINTER(ctypes.c_longlong)] + \
                           [ctypes.POINTER(ctypes.c_int)] + \
                           [ctypes.POINTER(ctypes.c_long)] + \
                           [ctypes.POINTER(ctypes.c_int)] * 7
    lib.cs_reset.restype = None
    lib.cs_seen_clear.restype = None
    lib.cs_seen_add.restype = None
    lib.cs_seen_add.argtypes = [ctypes.c_char_p]
    lib.cs_banned_clear.restype = None
    lib.cs_banned_add.restype = None
    lib.cs_banned_add.argtypes = [ctypes.c_int]
    lib.cs_set_flags.restype = None
    lib.cs_set_flags.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lib.cs_set_ttmate_fix.restype = None
    lib.cs_set_ttmate_fix.argtypes = [ctypes.c_int]
    lib.cs_set_qstalemate_fix.restype = None
    lib.cs_set_qstalemate_fix.argtypes = [ctypes.c_int]
    lib.cs_set_root_flags.restype = None
    lib.cs_set_root_flags.argtypes = [ctypes.c_int, ctypes.c_int]
    lib.cs_set_rc.restype = None
    lib.cs_set_rc.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lib.cs_set_bank_ext.restype = None
    lib.cs_set_bank_ext.argtypes = [ctypes.c_longlong]
    lib.cs_last_extended.restype = ctypes.c_int
    lib.cs_set_bank_ext_cfg.restype = None
    lib.cs_set_bank_ext_cfg.argtypes = [ctypes.c_int, ctypes.c_int]
    lib.cs_set_rep.restype = None
    lib.cs_set_rep.argtypes = [ctypes.c_int]
    lib.cs_last_root_stats.restype = None
    lib.cs_last_root_stats.argtypes = [ctypes.POINTER(ctypes.c_int),
                                       ctypes.c_int]
    lib.cs_last_salvaged.restype = ctypes.c_int
    lib.cs_last_main_frac.restype = ctypes.c_double
    lib.cs_iter_times.restype = ctypes.c_int
    lib.cs_iter_times.argtypes = [ctypes.POINTER(ctypes.c_double),
                                  ctypes.c_int]
    lib.cs_counters.restype = None
    lib.cs_counters.argtypes = [ctypes.POINTER(ctypes.c_longlong)] * 3 + \
                               [ctypes.POINTER(ctypes.c_longlong)]
    lib.cs_set_nnue.restype = None
    lib.cs_set_nnue.argtypes = [ctypes.c_int]
    lib.cs_get_nnue.restype = ctypes.c_int
    lib.cs_nnue_load.restype = ctypes.c_int
    lib.cs_nnue_load.argtypes = [ctypes.c_char_p]
    lib.cs_nnue_eval_f.restype = ctypes.c_double
    lib.cs_nnue_eval_f.argtypes = [ctypes.c_char_p, ctypes.c_int]
    lib.cs_nnue_eval.restype = ctypes.c_int
    lib.cs_nnue_eval.argtypes = [ctypes.c_char_p, ctypes.c_int]
    lib.cs_nnue_version.restype = ctypes.c_int
    lib.cs_set_nnue_inc.restype = None
    lib.cs_set_nnue_inc.argtypes = [ctypes.c_int]
    lib.cs_get_nnue_inc.restype = ctypes.c_int
    lib.cs_set_nnue_threat.restype = None
    lib.cs_set_nnue_threat.argtypes = [ctypes.c_int]
    lib.cs_get_nnue_threat.restype = ctypes.c_int
    lib.cs_nnue_threat_evals.restype = ctypes.c_longlong
    lib.cs_nnue_threat_reset.restype = None
    _lib = lib
    return lib


def _encode(board):
    return bytes(_CODE[p] if p is not None else 255 for p in board)


def nnue_inc_counters():
    """增量累加器计数（累计）。增量版和全量版的行为指纹本来就该
    一样，指纹分不出两臂；验明正身要靠 kwargs 回读加这个计数——
    增量臂搜完 makes/evals 必须非零。"""
    lib = _load()
    lib.cs_nnue_inc_counters.restype = None
    lib.cs_nnue_inc_counters.argtypes = [ctypes.POINTER(ctypes.c_longlong)] * 3
    m, e, l = (ctypes.c_longlong(0) for _ in range(3))
    lib.cs_nnue_inc_counters(ctypes.byref(m), ctypes.byref(e), ctypes.byref(l))
    return {'makes_tracked': m.value, 'inc_evals': e.value,
            'acc_levels_computed': l.value}


class Engine:
    """接口同 engine_v516r.Engine（定版口径 kwargs）。"""

    def __init__(self, depth=6, time_limit=6.0, use_book=True,
                 tt_mode='flat', mate_scan=True, tmfix=True,
                 qsfix=True, lazyeval=False, node_budget=6049792,
                 nnue=True, nnue_weights='join15-net.bin', nnue_incremental=True, nnue_v2=True, nnue_threat=True,
                 rootfix=True, rootreserve=False, node_bank=True, rep_split=2, bank_ext_fix=True,
                 black_book=True, black_book_path='black-book-v2.json',
                 red_book=True, red_book_path='red-book-full.json',
                 qcheck=1, qcheck_hang=1, qthreat=0, qcheck_qdmax=-1,
                 qcheck_evmax=0, threat_ext=0, bank_debt_guard=True, rules=True,
                 check_order=True,
                 futility=False, fut_d1=True, fut_d2=True,
                 fut_margin1=300, fut_margin2=550, fut_lmp1=6, fut_lmp2=12,
                 fut_nonpv=True, fut_ex_pressure=True, fut_ex_killer=True,
                 lmr2=False, lmr_min_depth=3, lmr_min_index=3,
                 lmr_base_milli=750, lmr_div_milli=2500,
                 lmr_hist1=2000, lmr_hist2=12000, real_king=0, placebo_tie=0,
                 see_mode=0, lmr_off=False, q_mode=0,
                 ttmate_fix=True, qstalemate_fix=True):
        if tt_mode != 'flat':
            raise ValueError('C engine implements flat TT only')
        self.depth = depth
        self.time_limit = time_limit
        self.use_book = use_book
        self.tt_mode = tt_mode
        self.mate_scan = mate_scan
        # 第三十七轮开关；tmfix 第三十八轮经拐子拍板随 C 版立基线正式默认开启
        # （第三十七轮三判据全过采纳）。
        # 第三十八轮采纳落实（2,400 局扩样配对，预注册判据）：LZ（lazyeval）
        # +3.25、QSNB（qsfix + 节点预算组合）+5.00 [CI +1.04, +8.96] 双双过线，
        # 故 qsfix/lazyeval 默认开启，节点预算 6,049,792 成为默认预算口径：
        # node_budget 非零且调用方未显式传 max_nodes 时，搜索按节点封顶、
        # 墙钟不生效（与 QSNB 臂 time_limit=null 口径一致）；要纯时钟口径
        # 须显式 node_budget=0。QS 单件与 LZNB 已毙，不在默认内。
        # 第三十九轮第 0 关裁决后回滚（拐子 2026-12-17 05:35 拍板）：
        # 四臂 4,800 局打完，UNION 对 CTL 优越性未证实（配对差 −0.29）、
        # 对 QSNB 非劣未证实（−0.96，CI 下界 −3.25 卡界），QSNB 账面
        # 第一（84.96%）；拐子决定不补跑、默认定 QSNB，故 lazyeval
        # 默认关闭，默认口径 = tmfix + qsfix + 节点预算 6,049,792。
        # 偏离预注册补跑条款的理由：四臂差距在噪声内、主线转拟合。
        # 注意新默认下定深指纹为 [42533, 25513, 74348]：清单 r39-g0
        # 所载 [42533, 25513, 57485] 是指纹程序只传默认 kwargs 时的
        # UNION 口径（四臂同值），不是 QSNB 显式口径，勿混。
        self.tmfix = tmfix
        self.qsfix = qsfix
        # r45 bug02（审计补丁02）：TT 杀棋分存入换距当前局面距离、读回
        # 按 ply 还原。默认开；关=未修旧行为，供筛选赛同二进制 A/B。
        self.ttmate_fix = ttmate_fix
        # r45 bug03（审计补丁03）：静态搜索递归未被将节点补困毙判负。
        # 默认开；关=未修旧行为，供筛选赛同二进制 A/B。
        self.qstalemate_fix = qstalemate_fix
        self.lazyeval = lazyeval
        self.node_budget = node_budget
        # 第四十一轮小网络开关（默认关）。开开关必须给权重路径，
        # 加载失败当场抛错，不许静默用旧评估顶替；lazyeval 的
        # cheap 评估与裕度是旧评估标度，禁止与网络同开。
        self.nnue = nnue
        self.nnue_weights = nnue_weights
        if nnue and lazyeval:
            raise ValueError('nnue + lazyeval forbidden: lazy margin '
                             'is calibrated to the hand eval scale')
        if nnue and not nnue_weights:
            raise ValueError('nnue=True requires nnue_weights path')
        # 增量累加器（默认关）：同权重、同前向，只是累加器沿搜索
        # 路径加减至多两个子而不是每次全量重算。float 顺序不同，
        # 分数不是逐位相同（量级见 round41/net-incremental-r41.md），
        # 所以它必须是显式开关，不能偷偷替换全量路径。
        self.nnue_incremental = nnue_incremental
        if nnue_incremental and not nnue:
            raise ValueError('nnue_incremental=True requires nnue=True')
        # r42 网络 v2（折叠特征，默认关）。版本真身在权重文件头里，
        # 这个开关是调用方的声明：加载后拿文件头版本跟声明对账，
        # 对不上当场抛错。关着（默认）只收 CQNN1，v1 行为逐位不变；
        # 开着只收 CQNN2。没有这个开关的话，清单里写错权重文件名
        # 会静默跑成另一版网络，指纹能抓大半，但抓错要抓在源头。
        self.nnue_v2 = nnue_v2
        if nnue_v2 and not nnue:
            raise ValueError('nnue_v2=True requires nnue=True')
        # r44 手工威胁旁路(默认关,关着与 r44 逐位一致)。开着只收
        # CQNN3(折叠主干+威胁块);CQNN3 文件也可以关着跑,主干
        # 就是 CQNN2,同权重开/关旁路正是干净的对照。C 侧开关是
        # 全局量,每步重新声明,不继承对手臂。
        self.nnue_threat = nnue_threat
        if nnue_threat and not nnue:
            raise ValueError('nnue_threat=True requires nnue=True')
        if nnue_threat and not nnue_v2:
            raise ValueError('nnue_threat=True requires nnue_v2=True (CQNN3 trunk is folded)')
        # 第四十一轮根层选着缺陷修复，2026-12-18 教练拍板转正：
        # rootfix 默认开、rootreserve 默认关。3,600 局三臂配对
        # （Actions 50053327727+续跑 50121866039）FIX−CTRL +13.46
        # 个得分点，95%CI [+11.65, +15.26]，负局 280→92；份额臂
        # RES−FIX −1.79，按预注册「份额不值」淘汰。rootfix=最小修
        # （界值不进最终同分带、复核中止只认精确候选、无精确回 PV、
        # 加深中止保留第一趟精确分）；rootreserve=份额复核（只在
        # rootfix 开时生效），开关留着不删。两开关全关与翻前默认
        # 逐位一致（57 局面等价对拍+CTRL 1,200 局同种子复现）。
        # 指纹协议关 mate_scan，开关开/关指纹同为
        # [85393, 37806, 108504]——验身必须带行为检查
        # （game459/452 旧默认送车、新默认走 PV）。回滚标签
        # default-pre-rootfix-r41（a776550）。
        self.rootfix = rootfix
        self.rootreserve = rootreserve
        # r42: 节点银行(软停白烧+掉分延长, 跨步守恒) 默认开 / 重复分向默认关。
        # 2026-12-19 教练拍板翻默认: 根层修复+网络v2+银行+借钱式难棋延长
        # +黑库v2, 就是天梯 320 局 1907.5 [1873.2,1944.0] 打的 COMBO43
        # (kwargs 逐项一致, 源码/权重/黑库哈希对 match_manifest_ladder_r43.json)。
        # 教练明说就按天梯测的版本原样翻, 短局借额保护这次不加——下场
        # 天梯前的待办(2 局短和棋单局节点比超 1.02, 借的钱没手数还)。
        # 回滚标签 default-pre-r43(1ce4ccb)。
        self.node_bank = node_bank
        # r43 难棋延长修法(默认开)。r42 银行的延长是死路径:每手至少花
        # 帽的 82%,余额数学上攒不过 0.2195B,而延长要余额>0.3B 才有帽差。
        # 修法不动普通手的帽,难棋(PV 新层掉>=100)帽抬到 base+0.6B 并持续
        # 到本手结束,透支的账后续手按一半摊还(帽=B+余额/2),欠太多
        # (余额<-0.5B)就不再延。探针:触发 13% 手,序列模拟总花销 0.9998B/手。
        self.bank_ext_fix = bank_ext_fix
        self.rep_split = rep_split
        # r44 叶面安静将军(qcheck,默认 1 开,天梯 1969.8 版;K1 筛选版 = qcheck=1/
        # qcheck_hang=1,其余三项 qthreat/qcheck_bounds/threat_ext 全
        # 关,跟 r44-qcheck-screen 清单逐项一致)。C 侧是全局量,每步
        # 重新声明,不继承对手臂。
        self.qcheck = qcheck
        self.qcheck_hang = qcheck_hang
        self.qthreat = qthreat
        self.qcheck_qdmax = qcheck_qdmax
        self.qcheck_evmax = qcheck_evmax
        self.threat_ext = threat_ext
        # r44 短局借额保护(默认开)。r43 天梯 2 局短重复和棋(搜索手
        # 20/13)单局节点比 1.0234/1.0462 超 1.02 审计线:借钱式延长
        # 局初先借 0.6B,短局没手数还。开着时累计欠账有天花板,随已搜
        # 手数放开:本手帽(普通帽和延长帽都夹)不许让累计花销越过
        # 1.018*累计名义-8192。8192 是 C 侧越界上界的两倍(主搜索中止
        # 在 2048 检查点、根复核最多再烧 2048,实花 < 帽+4096),所以
        # 任何时点停局单局比都 < 1.018,离 1.02 至少 0.002 余量。
        # 保护只夹帽、不动触发判据和摊还:余额正常时延长余量 =
        # 0.018*手数*B,约第 34 搜索手起 0.6B 借额全放开。书着不进
        # 银行也不进这本账,跟审计口径(总节点/(名义*搜索手数))一致。
        # 账挂在引擎实例上:一局一个实例才对(银行本身也一样)。
        self.bank_debt_guard = bank_debt_guard
        # r44 将军着排序+LMR不降深将军(默认关,关着逐位等于311b16c;
        # 筛选没过教练拍板前不许翻默认)。C侧全局量,每步搜索前重设。
        self.check_order = check_order
        # r44 搜索效率(默认全关=23089d9逐位):futility=深度<=2无用着/
        # 晚着剪枝,边距300/550帽6/12是占位,等地基线误差分布90分位;
        # lmr2=log减层表+验证级联一整件,验证不单独成开关。180验收
        # 集上不许调任何常数。C侧全局量,每步搜索前重设。
        self.futility=futility; self.fut_d1=fut_d1; self.fut_d2=fut_d2
        self.fut_margin1=fut_margin1; self.fut_margin2=fut_margin2
        self.fut_lmp1=fut_lmp1; self.fut_lmp2=fut_lmp2
        self.fut_nonpv=fut_nonpv; self.fut_ex_pressure=fut_ex_pressure
        self.fut_ex_killer=fut_ex_killer
        self.lmr2=lmr2; self.lmr_min_depth=lmr_min_depth
        self.lmr_min_index=lmr_min_index; self.lmr_base_milli=lmr_base_milli
        self.lmr_div_milli=lmr_div_milli; self.lmr_hist1=lmr_hist1
        self.lmr_hist2=lmr_hist2
        self.real_king = real_king  # 0关(默认逐位不变)/1悬子走真实攻击/2探针
        self.placebo_tie=placebo_tie
        # r44 亏本吃子标记(默认关=逐位不变;3=交错版,亏本吃子放有历史
        # 安静着之后冷安静着之前,540局面中盘节点-4.84%,300局回归没塌,
        # 教练 2026-12-21 拍板进锁定比赛配置)。C侧全局量,每步重声明。
        self.see_mode=see_mode
        # r44 q150 静态搜索边距150剪枝(默认关=逐位不变;5=边距150搭车版,
        # ordering-see/qsearch-report.md:540局面中盘几何省1.06%节点、
        # 一致率99.1%,单独不值得天梯,跟赢家线路打包一起上)。3/4/6 是
        # 试点旧臂备查;1诊断2降带没移植,传了直接报错,不许装开了。
        if q_mode not in (0,3,4,5,6):
            raise ValueError(f'q_mode={q_mode} 没移植(1诊断2降带只在 ordering-see/qwt),可用 0/3/4/5/6')
        self.q_mode=q_mode
        self.lmr_off=lmr_off  # flip test only: True disables legacy LMR too
        # r44 裁定守规矩(默认开,拐子 2026-12-19 拍板长将判负)。
        # 调用方传 history=(positions,moves) 时,adjudication.py 算根层
        # 禁着,C 根表硬拿掉;不传历史(指纹/验收集)行为逐位不变。
        self.rules = rules
        self._bank_nominal = 0
        self._bank_spent = 0
        self._bank_moves = 0
        self._bank = 0
        # 黑方深库(默认开,黑库v2 9715 条,执黑 1809.8->1884.1)。开开关必须给路径,加载失败当场抛错。书着不进
        # 节点银行:查库在银行记账之前返回,红书同法,名义预算按搜索手守恒。
        self.black_book = black_book
        self.black_book_path = black_book_path
        self._black_book = {}
        if black_book:
            if not black_book_path:
                raise ValueError('black_book=True requires black_book_path')
            p = black_book_path if os.path.isabs(black_book_path) else os.path.join(BASE, black_book_path)
            with open(p) as f:
                self._black_book = json.load(f)['moves']
            if not self._black_book:
                raise RuntimeError(f'black book empty: {p}')
        # r44 红方深库(默认开,教练 2026-12-19 拍板翻默认)。新库优先于硬编码 BOOK、
        # 没命中再落回 BOOK,不完全替代:新库的条目就是从 BOOK 的洞口往外
        # 扩的(模拟先走 BOOK、走出书的局面才入新库),单独拿出来路是断的;
        # 而且这样验证的开关最干净——red_book 开/关之外两臂逐项相同,
        # 量到的差就是新库本身的。BOOK 那 135 条没重筛(阶段切片实测红库着
        # 平均亏 2.2cp、0 坏手),动它等于同时改两个变量。
        # 判据同黑库:合法 + 不走进重复,书着不进节点银行(查库在记账前返回)。
        # 文件用补全版 red-book-full.json(15,816 条新条目,不含旧底子,
        # 旧底子就是硬编码 BOOK 本身)。
        self.red_book = red_book
        self.red_book_path = red_book_path
        self._red_book = {}
        if red_book:
            if not red_book_path:
                raise ValueError('red_book=True requires red_book_path')
            p = red_book_path if os.path.isabs(red_book_path) else os.path.join(BASE, red_book_path)
            with open(p) as f:
                self._red_book = json.load(f)['moves']
            if not self._red_book:
                raise RuntimeError(f'red book empty: {p}')
        self.nodes = 0
        self.last_stats = {}
        self._lib = _load()
        if self.nnue:
            self._nnue_load_checked()

    def _nnue_load_checked(self):
        rc = self._lib.cs_nnue_load(self._nnue_path().encode())
        if rc != 0:
            raise RuntimeError(f'nnue weights refused (rc={rc}): '
                               f'{self.nnue_weights}')
        want = 2 if self.nnue_v2 else 1
        got = self._lib.cs_nnue_version()
        if self.nnue_threat and got != 3:
            raise RuntimeError(
                f'nnue_threat=True needs CQNN3, {self.nnue_weights} '
                f'is CQNN{got}. Refusing.')
        if got == 3 and want == 2:
            got = 2  # CQNN3 主干就是折叠 v2,旁路开/关由 nnue_threat 管
        if got != want:
            raise RuntimeError(
                f'nnue version mismatch: nnue_v2={self.nnue_v2} wants '
                f'CQNN{want}, {self.nnue_weights} is CQNN{got}. Refusing.')

    def _nnue_path(self):
        p = self.nnue_weights
        return p if os.path.isabs(p) else os.path.join(BASE, p)

    def iter_times(self):
        """最近一次 best_move 各完成迭代的耗时（秒），线 2 测量用。"""
        buf = (ctypes.c_double * 128)()
        n = self._lib.cs_iter_times(buf, 128)
        return [buf[i] for i in range(min(n, 128))]

    def best_move(self, board, color, seen=None, max_nodes=0, history=None):
        lib = self._lib
        t_start = time.time()
        lib.cs_reset()
        lib.cs_set_flags(1 if self.tmfix else 0,
                         1 if self.qsfix else 0,
                         1 if self.lazyeval else 0)
        # 网络开关是 C 侧全局量：同进程红黑两臂交替走时，每步都
        # 重新声明本臂的开关（和权重路径，同路径加载是空操作），
        # 绝不继承上一步对手留下的状态。TT 每步 cs_reset 清空，
        # 两臂之间也没有置换表污染。
        if self.nnue:
            self._nnue_load_checked()
        lib.cs_set_nnue(1 if self.nnue else 0)
        # 增量钩子同样每步重声明：摘/接钩子都会作废累加器栈，
        # cs_root 再从根刷新，对手臂的栈没有机会漏进来。
        lib.cs_set_nnue_inc(1 if self.nnue_incremental else 0)
        lib.cs_set_nnue_threat(1 if self.nnue_threat else 0)
        lib.cs_set_root_flags(1 if self.rootfix else 0,
                              1 if self.rootreserve else 0)
        self.nodes = 0
        moves = _py.legal_moves(board, color)
        _banned = {}
        if self.rules and history is not None and moves:
            import adjudication as _adj
            _banned = _adj.losing_moves(board, color, history[0], history[1])
            if len(_banned) >= len(moves):
                _banned = {}  # 全禁不滤,宁可走也不崩(遥测会露)
        self._last_banned = {_py.move_to_uci(k): v for k, v in _banned.items()}
        if not moves:
            self.last_stats = {'completed_depth': 0, 'book': False,
                               'nodes': 0, 'seconds': 0.0}
            return None, -100000
        # 红方深库(r44,默认关;优先于硬编码 BOOK,没命中/不合法/走进重复
        # 都落回下面的 BOOK,BOOK 再没命中才搜索。判据同黑库)
        if self.red_book and color == 'r':
            uci = self._red_book.get(_py.to_fen(board, color))
            if uci is not None:
                bm = _py.uci_to_move(uci)
                if bm in moves:
                    cap = board[bm[1]]
                    board[bm[1]] = board[bm[0]]
                    board[bm[0]] = None
                    repeat = bool(seen) and _py.to_fen(board, 'b') in seen
                    board[bm[0]] = board[bm[1]]
                    board[bm[1]] = cap
                    if not repeat and bm not in _banned:
                        self.last_stats = {
                            'completed_depth': 0, 'book': True,
                            'red_book': True, 'nodes': 0,
                            'seconds': round(time.time() - t_start, 3)}
                        return bm, _py.evaluate(board)
        # 开局库（仅红方；与 Python best_move 同位置、同判据）
        if self.use_book and color == 'r':
            bm = _py.BOOK.get(_py.to_fen(board, color))
            if bm is not None and bm in moves:
                cap = board[bm[1]]
                board[bm[1]] = board[bm[0]]
                board[bm[0]] = None
                repeat = bool(seen) and _py.to_fen(board, 'b') in seen
                board[bm[0]] = board[bm[1]]
                board[bm[1]] = cap
                if not repeat and bm not in _banned:
                    self.last_stats = {
                        'completed_depth': 0, 'book': True, 'nodes': 0,
                        'seconds': round(time.time() - t_start, 3)}
                    return bm, _py.evaluate(board)
        # 黑方深库(开关默认关;判据同红书:合法 + 不走进重复)
        if self.black_book and color == 'b':
            uci = self._black_book.get(_py.to_fen(board, color))
            if uci is not None:
                bm = _py.uci_to_move(uci)
                if bm in moves:
                    cap = board[bm[1]]
                    board[bm[1]] = board[bm[0]]
                    board[bm[0]] = None
                    repeat = bool(seen) and _py.to_fen(board, 'r') in seen
                    board[bm[0]] = board[bm[1]]
                    board[bm[1]] = cap
                    if not repeat and bm not in _banned:
                        self.last_stats = {
                            'completed_depth': 0, 'book': True,
                            'black_book': True, 'nodes': 0,
                            'seconds': round(time.time() - t_start, 3)}
                        return bm, _py.evaluate(board)
        lib.cs_banned_clear()
        for _mv in _banned:
            lib.cs_banned_add(_mv[0] * 90 + _mv[1])
        lib.cs_seen_clear()
        if seen:
            for fen in seen:
                lib.cs_seen_add(fen.encode())
        out_move = ctypes.c_int(-1)
        out_score = ctypes.c_int(0)
        out_nodes = ctypes.c_longlong(0)
        out_completed = ctypes.c_int(0)
        out_tt = ctypes.c_long(0)
        scan = [ctypes.c_int(0) for _ in range(7)]
        tl = self.time_limit if self.time_limit else 0.0
        # 第三十八轮默认预算口径：node_budget 生效且调用方未显式给
        # max_nodes 时按节点封顶、墙钟不生效（QSNB 臂口径）；显式
        # max_nodes 的调用（验明正身运行器各臂）逐字旧行为。
        if max_nodes > 0:
            cap = max_nodes
        elif self.node_budget:
            cap = int(self.node_budget)
            tl = 0.0
        else:
            cap = 0
        # 重复罚分:0旧法(>−64扣515) 1=r42分向(封顶900) 2=r44封顶120
        # (默认;repetition-gate 门实测,True 仍兼容=1)。无 seen 时不进搜索。
        lib.cs_set_rep(int(self.rep_split))
        lib.cs_set_qcheck(int(self.qcheck), int(self.qcheck_hang))
        lib.cs_set_placebo_tie(int(self.placebo_tie))
        lib.cs_see_clear(); lib.cs_see_set(int(self.see_mode))  # r44 SEE;每步重声明,不继承对手臂
        lib.cs_q_set(int(self.q_mode))  # r44 q150;同上,每步重声明
        lib.cs_set_real_king(int(self.real_king))  # r44 幻影将帅;每步重声明,不继承对手臂
        lib.cs_set_ttmate_fix(1 if self.ttmate_fix else 0)  # r45 bug02;每步重声明,不继承对手臂
        lib.cs_set_qstalemate_fix(1 if self.qstalemate_fix else 0)  # r45 bug03;每步重声明,不继承对手臂
        lib.cs_set_check_order(1 if self.check_order else 0)
        lib.cs_set_qthreat(int(self.qthreat))
        lib.cs_set_qcheck_bounds(int(self.qcheck_qdmax),
                                 int(self.qcheck_evmax))
        lib.cs_set_threat_ext(int(self.threat_ext))
        lib.cs_set_futility(1 if self.futility else 0,
            1 if self.fut_d1 else 0, 1 if self.fut_d2 else 0,
            int(self.fut_margin1), int(self.fut_margin2),
            int(self.fut_lmp1), int(self.fut_lmp2),
            1 if self.fut_nonpv else 0, int(self.fut_ex_pressure),
            1 if self.fut_ex_killer else 0)
        lib.cs_set_lmr_off(1 if self.lmr_off else 0)
        lib.cs_set_lmr2(1 if self.lmr2 else 0, int(self.lmr_min_depth),
            int(self.lmr_min_index), int(self.lmr_base_milli),
            int(self.lmr_div_milli), int(self.lmr_hist1), int(self.lmr_hist2))
        _bank_allowance = 0
        _guard_ceiling = None
        _ext_cap_final = 0
        if self.node_bank and cap > 0:
            _bank_allowance = cap
            self._bank += cap
            _bal = self._bank - cap
            if self.bank_ext_fix:
                base_cap = min(self._bank, int(cap * 1.30)) if _bal >= 0 else int(cap + 0.5 * _bal)
                ext_cap = base_cap + int(cap * 0.60) if _bal > -0.5 * cap else base_cap
                lib.cs_set_bank_ext_cfg(100, 1)
            else:
                base_cap = min(self._bank, int(cap * 1.30))
                ext_cap = min(self._bank, int(cap * 2.20))
                lib.cs_set_bank_ext_cfg(150, 0)
            if self.bank_debt_guard:
                # 累计天花板(见 __init__ 注释):先把本手名义记进账,
                # 本手能花的上限 = 1.018*累计名义 - 8192 - 已花。
                # 普通帽正常情况下夹不住(余额正时普通帽<=B+余额,
                # 累计到不了名义;欠账时普通帽=B+余额/2,只还一半),
                # 两个帽一起夹是防账被外部改乱时兜底。上限至少 1:
                # 名义小到 8192 都盖不住时宁可让帽贴地,也不许负帽
                # 把 C 侧的无帽语义(<=0 不中止)触发出来。
                self._bank_nominal += cap
                self._bank_moves += 1
                _guard_ceiling = int(self._bank_nominal * 1.018) - 8192
                _allowed = max(1, _guard_ceiling - self._bank_spent)
                base_cap = min(base_cap, _allowed)
                ext_cap = min(ext_cap, _allowed)
            lib.cs_set_rc(180, 40, 2); lib.cs_set_bank_ext(ext_cap)
            cap = base_cap
            _ext_cap_final = ext_cap
        else:
            lib.cs_set_rc(0, 40, 0); lib.cs_set_bank_ext(0)
        ok = lib.cs_root(_encode(board), 0 if color == 'r' else 1,
                         self.depth, tl, 1 if self.mate_scan else 0,
                         cap, ctypes.byref(out_move),
                         ctypes.byref(out_score), ctypes.byref(out_nodes),
                         ctypes.byref(out_completed), ctypes.byref(out_tt),
                         *[ctypes.byref(s) for s in scan])
        if not ok:
            self.last_stats = {'completed_depth': 0, 'book': False,
                               'nodes': 0, 'seconds': 0.0}
            return None, -100000
        self.nodes = out_nodes.value
        stats = {'completed_depth': out_completed.value, 'book': False,
                 'nodes': out_nodes.value, 'tt_size': out_tt.value,
                 'mate_scan_worst': (scan[1].value if scan[0].value
                                     else None),
                 'seconds': round(time.time() - t_start, 3),
                 'salvaged': lib.cs_last_salvaged(),
                 'main_frac': round(lib.cs_last_main_frac(), 4)}
        _pc=(ctypes.c_longlong*10)(); lib.cs_prune_counters(_pc,10)
        stats['prune_counters']=dict(zip(
            ('fut1','fut2','lmp1','lmp2','ex_check','ex_pressure',
             'lmr_reduced','lmr_research','lmr_false','fut_nodes'),
            [int(x) for x in _pc]))
        _qs = ctypes.c_longlong(0)
        _ls = ctypes.c_longlong(0)
        _lt = ctypes.c_longlong(0)
        _hist = (ctypes.c_longlong * 6)()
        lib.cs_counters(ctypes.byref(_qs), ctypes.byref(_ls),
                        ctypes.byref(_lt), _hist)
        stats['qsfix_triggers'] = _qs.value
        stats['lazy_skips'] = _ls.value
        stats['lazy_total'] = _lt.value
        stats['lazy_hist'] = [int(x) for x in _hist]
        if scan[0].value:
            stats.update({'root_tie_group': scan[2].value,
                          'root_rechecked': scan[3].value,
                          'root_deepened': scan[4].value,
                          'root_recheck_aborted': scan[5].value,
                          'root_band': scan[6].value})
            _rs = (ctypes.c_int * 10)()
            lib.cs_last_root_stats(_rs, 10)
            stats.update({
                'root_recheck_attempted': _rs[0],
                'root_recheck_first_ok': _rs[1],
                'root_deep_attempted': _rs[2],
                'root_deep_aborted': _rs[3],
                'root_eligible': _rs[4],
                'root_source': _rs[5],
                'root_pv': _py.move_to_uci((_rs[6] // 90, _rs[6] % 90)),
                'root_pv_score': _rs[7],
                'root_nodes_main': _rs[8],
                'root_nodes_first': _rs[9]})
        if _bank_allowance:
            self._bank -= out_nodes.value
            stats['bank_after'] = self._bank
            stats['bank_extended'] = lib.cs_last_extended()
            stats['bank_base_cap'] = cap
            stats['bank_ext_cap'] = _ext_cap_final
            if self.bank_debt_guard:
                self._bank_spent += out_nodes.value
                stats['bank_moves'] = self._bank_moves
                stats['bank_cum_ratio'] = round(
                    self._bank_spent / self._bank_nominal, 6)
        stats['banned'] = self._last_banned
        self.last_stats = stats
        m = out_move.value
        return (m // 90, m % 90), out_score.value
