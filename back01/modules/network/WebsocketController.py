import secrets
import asyncio
import websockets
import json
from modules.utils import Command, ConfigLoader, CommandLogger, logger
from modules.sectorServer import EngineSector_interactor
import time
from modules.users_controller import UsersControler

BROADCAST_INTERVAL = 0.02      # частота рассылки состояния (~50 Гц)
BROKEN_CONNECTION_TIMEOUT = 10  # секунд без входящих сообщений до принудительного разрыва


class ConnectionController:
    # токен коннекшна должен быть связан с id viewer и с id controller
    connections = {}
    connection_ips = {}
    controlled_entiies = {}
    last_activities = {}
    server = EngineSector_interactor()

    async def handler(websocket):
        token = secrets.token_urlsafe(12)
        ConnectionController.connections[token] = websocket
        ConnectionController.controlled_entiies[token] = None
        # в websockets>=12 у соединения нет .origin/.path — используем remote_address
        remote = getattr(websocket, "remote_address", None)
        ConnectionController.connection_ips[token] = (
            remote[0] if remote else "unknown")
        ConnectionController.last_activities[token] = time.perf_counter()
        try:
            async for message in websocket:
                ConnectionController.last_activities[token] = time.perf_counter()
                message_data = json.loads(message)
                command = Command(message_data)
                CommandLogger().add(command)
                if command.contains_level("connection"):
                    ConnectionController.proceed_command(token, command)
                else:
                    ConnectionController.server.proceed_command(message_data)
        except websockets.ConnectionClosed:
            pass
        except Exception as e:
            logger.warning("ws handler error: %s", repr(e))
        finally:
            ConnectionController.clear_connection(token)

    async def main():
        ip = ConfigLoader().get("system.ip")
        port = ConfigLoader().get("system.ws_port", int)
        async with websockets.serve(ConnectionController.handler, ip, port):
            while 1:
                await asyncio.sleep(0.04)

    def clear_connection(token):
        ConnectionController.connections.pop(token, None)
        ConnectionController.controlled_entiies.pop(token, None)
        ConnectionController.connection_ips.pop(token, None)
        ConnectionController.last_activities.pop(token, None)

    async def clear_broken_connections():
        while 1:
            timestamp_now = time.perf_counter()
            tokens = list(ConnectionController.connections.keys())
            for token in tokens:
                ws = ConnectionController.connections.get(token)
                if ws is None:
                    continue
                last = ConnectionController.last_activities.get(token)
                if last is None:
                    continue
                if timestamp_now - last > BROKEN_CONNECTION_TIMEOUT:
                    try:
                        await ws.close()
                    except Exception:
                        pass
                    ConnectionController.clear_connection(token)
            await asyncio.sleep(2)

    def proceed_command(token, command: Command):
        if command.get_action() == "take_control_on_entity":
            ConnectionController.controlled_entiies[token] = command.get_params()['target_id']
        if command.get_action() == "auth_login":
            password = command.get_params()["password"]
            UsersControler().auth_ws(token, password)

        if command.get_action() == "auth_logout":
            pass

    async def broadcast():
        while 1:
            try:
                tokens = list(ConnectionController.connections.keys())
                send_tasks = {}
                for token in tokens:
                    ws = ConnectionController.connections.get(token)
                    if ws is None:
                        ConnectionController.clear_connection(token)
                        continue
                    try:
                        if UsersControler().is_token_expired(token):
                            await ws.close()
                            ConnectionController.clear_connection(token)
                            continue
                        data = ConnectionController.server.get_sector_map(
                            ConnectionController.controlled_entiies.get(token))
                        send_tasks[token] = asyncio.create_task(
                            ws.send(json.dumps(data)))
                    except (websockets.ConnectionClosedOK, websockets.ConnectionClosedError):
                        ConnectionController.clear_connection(token)
                    except Exception as e:
                        logger.warning("broadcast prepare error: %s", repr(e))
                        ConnectionController.clear_connection(token)

                # конкурентно ожидаем завершения всех отправок
                for token, task in send_tasks.items():
                    try:
                        await task
                    except (websockets.ConnectionClosedOK, websockets.ConnectionClosedError):
                        ConnectionController.clear_connection(token)
                    except Exception as e:
                        logger.warning("broadcast send error: %s", repr(e))
                        ConnectionController.clear_connection(token)
            except Exception as e:
                logger.warning("broadcast loop error: %s", repr(e))
            await asyncio.sleep(BROADCAST_INTERVAL)
