"""统一异常（全平台共用，禁止各模块另定义自己的异常基类）。"""


class GradswarmError(Exception):
    """平台内所有可预期错误的基类。"""


class ConfigError(GradswarmError):
    """配置缺失/非法。"""


class ProviderError(GradswarmError):
    """模型提供方调用失败（网络、鉴权、配额）。"""


class GateError(GradswarmError):
    """闸门未通过且重做不到位。"""
