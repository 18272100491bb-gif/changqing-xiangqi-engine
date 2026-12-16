#!/usr/bin/env python3
"""从 engine_v516r.py 机械生成 instr36_engine.py：只加一处插桩——
search/qsearch 入口的中止检查点（与 C 侧 abort_check 完全同位：
nodes 计数后、(nodes & 2047)==0 处）额外接受 node_cap：
nodes >= node_cap 时同样抛 TimeoutError。这样时间层可以用
"max_nodes 同点触发"做确定性对拍：C 版与插桩 Python 在同一
节点数中止，比较中止后的 best/score/completed/root 复核回滚。

其余字节与 engine_v516r.py 一致（生成后由 csearch_check 断言：
除三处替换外 diff 为空）。不要手改 instr36_engine.py。
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))

OLD_CHECK = """        if self.deadline is not None and (self.nodes & 2047) == 0 \\
                and _time() > self.deadline:
            raise TimeoutError"""
NEW_CHECK = """        if (self.nodes & 2047) == 0 and \\
                ((self.deadline is not None and _time() > self.deadline)
                 or (self.node_cap and self.nodes >= self.node_cap)):
            raise TimeoutError"""
OLD_INIT = """        self.deadline = None
        self.last_stats = {}"""
NEW_INIT = """        self.deadline = None
        self.node_cap = 0
        self.last_stats = {}"""


def main():
    src = open(os.path.join(BASE, 'engine_v516r.py')).read()
    n_check = src.count(OLD_CHECK)
    assert n_check == 2, f'中止检查点应恰有 2 处（search/qsearch），实 {n_check}'
    src = src.replace(OLD_CHECK, NEW_CHECK)
    assert src.count(OLD_INIT) == 1
    src = src.replace(OLD_INIT, NEW_INIT)
    header = ('# 本文件由 gen_instr36.py 从 engine_v516r.py 机械生成'
              '（仅 node_cap 插桩），勿手改。\n')
    out = os.path.join(BASE, 'instr36_engine.py')
    with open(out, 'w') as f:
        f.write(header + src)
    print('wrote', out)


if __name__ == '__main__':
    main()
