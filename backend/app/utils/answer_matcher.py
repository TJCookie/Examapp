"""答案标准化比较工具。

支持所有题型的判分逻辑，在后端执行以确保安全性。
"""

import re


def normalize_answer(raw: str) -> str:
    """标准化答案字符串。

    规则：
        - 去首尾空白
        - 全角数字/字母转半角
        - 全角标点转半角
        - 多个连续空白压缩为单个空格
        - 统一为小写（英文不区分大小写）

    Args:
        raw: 原始答案字符串

    Returns:
        标准化后的字符串
    """
    if not raw:
        return ""

    result = raw.strip()

    # 全角数字 → 半角
    _full_to_half_digits: dict[int, int] = {
        0xFF10: 0x30,  # ０ → 0
        0xFF11: 0x31,  # １ → 1
        0xFF12: 0x32,  # ２ → 2
        0xFF13: 0x33,  # ３ → 3
        0xFF14: 0x34,  # ４ → 4
        0xFF15: 0x35,  # ５ → 5
        0xFF16: 0x36,  # ６ → 6
        0xFF17: 0x37,  # ７ → 7
        0xFF18: 0x38,  # ８ → 8
        0xFF19: 0x39,  # ９ → 9
    }
    # 全角大写字母 → 半角
    _full_to_half_upper: dict[int, int] = {c: c - 0xFEE0 for c in range(0xFF21, 0xFF3B)}
    # 全角小写字母 → 半角
    _full_to_half_lower: dict[int, int] = {c: c - 0xFEE0 for c in range(0xFF41, 0xFF5B)}
    _all_full_to_half = {**_full_to_half_digits, **_full_to_half_upper, **_full_to_half_lower}

    result = result.translate(_all_full_to_half)

    # 全角标点 → 半角（只处理直接影响匹配的标点）
    result = result.replace("　", " ")   # 全角空格
    result = result.replace("，", ",")    # ，
    result = result.replace("．", ".")    # ．
    result = result.replace("；", ";")    # ；
    result = result.replace("：", ":")    # ：
    result = result.replace("（", "(")    # （
    result = result.replace("）", ")")    # ）

    # 压缩多余空白
    result = re.sub(r"\s+", " ", result)

    # 小写化
    result = result.lower()

    # 移除外层引号
    result = result.strip("\"'""'""")

    return result


def match_single_choice(user_answer: str, correct_answer: str) -> bool:
    """单选题：用户答案与正确答案完全相等（标准化后）。"""
    return normalize_answer(user_answer) == normalize_answer(correct_answer)


def match_multi_choice(user_answer: str, correct_answer: str) -> bool:
    """多选题：用户勾选集合与正确答案集合完全一致（顺序无关）。

    不设部分得分，漏选或多选均判定为错误。

    Args:
        user_answer: 用户提交的答案（如 "ABC" 或 "A,B,C" 或 "A B C"）
        correct_answer: 标准答案（如 "ABC" 或 "A,B,C"）

    Returns:
        是否完全一致
    """
    u = normalize_answer(user_answer)
    c = normalize_answer(correct_answer)

    # 提取所有字母
    u_letters = set(re.findall(r"[a-z]", u))
    c_letters = set(re.findall(r"[a-z]", c))

    return u_letters == c_letters


def match_true_false(user_answer: str, correct_answer: str) -> bool:
    """判断题：标准化后完全相等。

    处理'正确'/'对'/'√' → 正确，'错误'/'错'/'×' → 错误
    """
    u = normalize_answer(user_answer)
    c = normalize_answer(correct_answer)

    # 统一真值映射
    true_set = {"正确", "对", "√", "true", "v", "yes", "t", "1"}
    false_set = {"错误", "错", "×", "false", "x", "no", "f", "0"}

    def _resolve(val: str) -> str:
        if val in true_set:
            return "正确"
        if val in false_set:
            return "错误"
        return val

    return _resolve(u) == _resolve(c)


def match_fill_blank(user_answer: str, correct_answer: str) -> bool:
    """填空题：标准化后比较，支持多个等价答案。

    correct_answer 中可以使用 | 分隔多个等价答案，匹配任一即可。

    例：
        correct_answer = "TCP|传输控制协议"
        user_answer = "tcp" → 匹配 "tcp"
    """
    u = normalize_answer(user_answer)
    # 按 | 拆分等价答案
    correct_options = [normalize_answer(opt) for opt in correct_answer.split("|")]

    # 去掉空格比较（填空题容忍多余空格）
    u_no_space = u.replace(" ", "")
    for c in correct_options:
        c_no_space = c.replace(" ", "")
        if u_no_space == c_no_space:
            return True

    return False


def match_short_answer(user_answer: str, correct_answer: str) -> bool:
    """简答题：仅记录不自动判分，始终返回 True。

    实际判分由用户自行比对参考答案完成。
    """
    _ = (user_answer, correct_answer)  # unused
    return True  # 简答题不自动判分


def check_answer(
    question_type: str,
    user_answer: str,
    correct_answer: str,
) -> bool:
    """统一判分入口。

    Args:
        question_type: single_choice | multi_choice | true_false | fill_blank | short_answer
        user_answer: 用户提交的答案
        correct_answer: 数据库中存储的正确答案

    Returns:
        是否判定为正确
    """
    matchers = {
        "single_choice": match_single_choice,
        "multi_choice": match_multi_choice,
        "true_false": match_true_false,
        "fill_blank": match_fill_blank,
        "short_answer": match_short_answer,
    }

    matcher = matchers.get(question_type)
    if matcher is None:
        raise ValueError(f"不支持的题型: {question_type}")

    return matcher(user_answer, correct_answer)
