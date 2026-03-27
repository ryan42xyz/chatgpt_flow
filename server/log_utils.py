"""
Log utilities for Agent Runtime
统一管理所有日志文件路径
"""

import os
from pathlib import Path
from datetime import datetime


# 基础日志目录
def get_log_base_dir():
    """获取日志基础目录"""
    workspace_root = Path(__file__).parent.parent.parent
    log_dir = workspace_root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def get_agent_runtime_log_file():
    """获取 Agent Runtime 主日志文件路径"""
    log_dir = get_log_base_dir()
    return log_dir / "agent_runtime.log"


def get_inputs_dir():
    """获取输入文件目录（prompts）"""
    log_dir = get_log_base_dir()
    inputs_dir = log_dir / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    return inputs_dir


def get_outputs_dir():
    """获取输出文件目录（model outputs）"""
    log_dir = get_log_base_dir()
    outputs_dir = log_dir / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    return outputs_dir


def get_llm_model_log_dir():
    """获取 LLM Model 日志目录"""
    log_dir = get_log_base_dir()
    llm_log_dir = log_dir / "llm_model"
    llm_log_dir.mkdir(parents=True, exist_ok=True)
    return llm_log_dir


def get_timestamped_filename(prefix, suffix, subdir=None):
    """生成带时间戳的文件名"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]  # 毫秒精度
    filename = f"{prefix}_{timestamp}{suffix}"
    
    if subdir == "inputs":
        return get_inputs_dir() / filename
    elif subdir == "outputs":
        return get_outputs_dir() / filename
    elif subdir == "llm_model":
        return get_llm_model_log_dir() / filename
    else:
        return get_log_base_dir() / filename


def write_log(message, log_file=None):
    """写入日志到文件"""
    if log_file is None:
        log_file = get_agent_runtime_log_file()
    
    # 确保目录存在
    log_file.parent.mkdir(parents=True, exist_ok=True)
    
    # 追加写入
    with open(log_file, 'a', encoding='utf-8') as f:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        f.write(f"[{timestamp}] {message}\n")
        f.flush()


