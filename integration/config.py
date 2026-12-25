"""集成层配置：模式、路径、功能开关。"""
from __future__ import annotations
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = PROJECT_ROOT.parent

MODE_MOCK = 'mock'
MODE_MANUAL = 'manual'
MODE_LIVE = 'live'
MODES = (MODE_MOCK, MODE_MANUAL, MODE_LIVE)
MODE_LABELS = {
    MODE_MOCK: '合成模拟（mock）· 回执为合成数据，不代表真实员工或生产审批',
    MODE_MANUAL: '人工交接（manual）· 派工单等待人工/真实员工回填，后端校验后流转',
    MODE_LIVE: '在线适配（live）· 仅当显式配置并实测通过后可用；未验证不宣称可用',
}


def default_mode():
    m = (os.environ.get('NOVA_AGENT_MODE') or 'mock').strip().lower()
    return m if m in MODES else MODE_MOCK


def monitor_enabled():
    return (os.environ.get('MONITOR_ENABLED') or '').strip().lower() in ('1', 'true', 'yes', 'on')


def auto_orchestrate():
    """任务解析为待复核后是否自动启动默认模式（mock）五岗协作；可用 NOVA_AUTO_ORCHESTRATE=0 关闭。"""
    return (os.environ.get('NOVA_AUTO_ORCHESTRATE') or '1').strip().lower() not in ('0', 'false', 'no', 'off')


FINAL_PACKAGE_DIR = WORKSPACE_ROOT / 'NovaCrest-LangHub-定稿交付-20261223'
FINAL_PROTOCOL_DIR = FINAL_PACKAGE_DIR / '04_联合协议与校验工具'
# 13:07 定稿包内六个技能 zip 解出的运行时副本（含 A 岗 5263505f 版 verify.py）。
# .claude/skills 挂载为只读且 A 岗为旧 15649B/be1e43a1 快照，不能原地替换，故默认读这里。
FINAL_SKILLS_DIR = PROJECT_ROOT / 'vendor' / 'langhub-final-20261223' / 'skills'


def skills_dir():
    """返回生效的六岗技能目录：环境变量优先，其次定稿包解出的可写运行时副本。"""
    env = os.environ.get('NOVA_SKILLS_DIR')
    candidates = [Path(env)] if env else []
    candidates += [FINAL_SKILLS_DIR]
    for c in candidates:
        if (c / 'order-contract' / 'scripts' / 'verify.py').is_file() and \
                (c / 'draft-route' / 'scripts' / 'verify.py').is_file():
            return c
    return None


ROLE_SKILLS = {
    'A': 'draft-route',
    'B': 'colorway-check',
    'C': 'artwork-check',
    'D': 'bom-check',
    'Q': 'cross-review',
    'order': 'order-contract',
}


def role_verify_script(role):
    base = skills_dir()
    if not base:
        return None
    skill = ROLE_SKILLS.get(role)
    if not skill:
        return None
    path = base / skill / 'scripts' / 'verify.py'
    return path if path.is_file() else None


def protocol_dir():
    """联合协议目录：环境变量优先，默认只读 13:07 定稿包 04_联合协议与校验工具。"""
    env = os.environ.get('NOVA_PROTOCOL_DIR')
    candidates = [Path(env)] if env else []
    candidates += [FINAL_PROTOCOL_DIR]
    for c in candidates:
        if (c / 'verify.py').is_file():
            return c
    return None


def live_config():
    """live 适配器配置。当前 LangHub 无已验证开放 HTTP 契约，默认保持关闭。"""
    url = (os.environ.get('NOVA_LANGHUB_LIVE_URL') or '').strip()
    token = (os.environ.get('NOVA_LANGHUB_LIVE_TOKEN') or '').strip()
    timeout = float(os.environ.get('NOVA_LANGHUB_LIVE_TIMEOUT') or '30')
    return dict(url=url, token=token, timeout=timeout, enabled=bool(url and token and os.environ.get('NOVA_LANGHUB_LIVE_VERIFIED') == '1'))
