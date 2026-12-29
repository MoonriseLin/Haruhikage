# -*- coding: utf-8 -*-
"""C2C好友聊天中处理 / 指令的示例"""
import os

import botpy
from botpy import logging
from botpy.ext.command_util import Commands
from botpy.ext.cog_yaml import read
from botpy.message import C2CMessage
from botpy.api import BotAPI

test_config = read(os.path.join(os.path.dirname(__file__), "config.yaml"))
_log = logging.get_logger()


@Commands("/help", "/帮助")
async def cmd_help(api: BotAPI, message: C2CMessage, params=None):
    """回复帮助信息"""
    _log.info(f"[指令] help, 参数: {params}")
    await api.post_c2c_message(
        openid=message.author.user_openid,
        msg_type=0,
        msg_id=message.id,
        content="可用指令：\n/help - 帮助\n/ping - 延迟测试\n/echo xxx - 复读\n/jrlp - 查看你的用户ID",
    )
    return True


@Commands("/ping")
async def cmd_ping(api: BotAPI, message: C2CMessage, params=None):
    """延迟测试"""
    _log.info(f"[指令] ping")
    await api.post_c2c_message(
        openid=message.author.user_openid,
        msg_type=0,
        msg_id=message.id,
        content="pong!",
    )
    return True


@Commands("/echo")
async def cmd_echo(api: BotAPI, message: C2CMessage, params=None):
    """复读"""
    _log.info(f"[指令] echo, 参数: {params}")
    if params:
        await api.post_c2c_message(
            openid=message.author.user_openid,
            msg_type=0,
            msg_id=message.id,
            content=params,
        )
    else:
        await api.post_c2c_message(
            openid=message.author.user_openid,
            msg_type=0,
            msg_id=message.id,
            content="用法: /echo <要复读的内容>",
        )
    return True


@Commands("/jrlp")
async def cmd_jrlp(api: BotAPI, message: C2CMessage, params=None):
    """返回消息的所有相关信息"""
    _log.info(f"[指令] jrlp")

    # 收集 BaseMessage + C2CMessage 所有公开属性
    info_lines = ["===== 消息信息 ====="]

    # 消息基础字段 (BaseMessage.__slots__)
    info_lines.append(f"id: {message.id}")
    info_lines.append(f"content: {message.content}")
    info_lines.append(f"timestamp: {message.timestamp}")
    info_lines.append(f"msg_seq: {message.msg_seq}")
    info_lines.append(f"event_id: {message.event_id}")

    # 引用
    if message.message_reference:
        info_lines.append(f"message_reference.message_id: {message.message_reference.message_id}")

    # mentions
    if message.mentions:
        for i, m in enumerate(message.mentions):
            info_lines.append(f"mentions[{i}]: {dict((k, v) for k, v in vars(m).items())}")

    # attachments
    if message.attachments:
        for i, a in enumerate(message.attachments):
            info_lines.append(f"attachments[{i}]: {dict((k, v) for k, v in vars(a).items())}")

    # 作者信息 (C2CMessage._User)
    author_fields = {k: v for k, v in vars(message.author).items()}
    info_lines.append(f"author: {author_fields}")

    content = "\n".join(info_lines)
    _log.info(f"[jrlp结果]\n{content}")

    await api.post_c2c_message(
        openid=message.author.user_openid,
        msg_type=0,
        msg_id=message.id,
        content=content,
    )
    return True


class MyClient(botpy.Client):
    async def on_c2c_message_create(self, message: C2CMessage):
        # 遍历注册的指令handler
        handlers = [cmd_help, cmd_ping, cmd_echo, cmd_jrlp]
        for handler in handlers:
            if await handler(api=self.api, message=message):
                return  # 命中后不再继续匹配

        # 没有匹配的指令，走默认回复
        _log.info(f"[消息] 未匹配指令: {message.content}")


if __name__ == "__main__":
    intents = botpy.Intents(public_messages=True)
    client = MyClient(intents=intents)
    client.run(appid=test_config["appid"], secret=test_config["secret"])
