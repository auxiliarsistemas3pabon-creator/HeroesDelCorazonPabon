"""Consumidor WebSocket de eventos de aplicación, agrupado por rol autenticado."""

import asyncio
import json
import time

from channels.generic.websocket import AsyncWebsocketConsumer

from users.models import User


def _max_sockets():
    from django.conf import settings

    return getattr(settings, "REALTIME_MAX_SOCKETS", 300)


class EventsConsumer(AsyncWebsocketConsumer):
    """Entrega notificaciones mínimas a usuarios autenticados y cierra sesiones no válidas.

    Solo acepta boss, superadmin y collaborator sin cambio de contraseña pendiente.
    No acepta mensajes del cliente y cierra el socket cuando vence el access token.

    Tope de sockets por proceso (REALTIME_MAX_SOCKETS): daphne en Windows usa select(), que admite ~512 conexiones
    en TOTAL (HTTP + WebSocket); al superarlas el proceso entero se cae. Por encima del tope se rechaza el socket
    (código 4429) y el navegador reintenta más tarde; la API HTTP sigue funcionando.
    """

    open_sockets = 0

    async def connect(self):
        if EventsConsumer.open_sockets >= _max_sockets():
            await self.close(code=4429)
            return
        user = self.scope.get("user")
        if (
            user is None
            or not user.is_authenticated
            or user.password_change_required
            or user.role not in {User.Role.BOSS, User.Role.SUPERADMIN, User.Role.COLLABORATOR}
        ):
            await self.close(code=4401)
            return

        self.group_name = (
            "realtime.managers"
            if user.role in {User.Role.BOSS, User.Role.SUPERADMIN}
            else "realtime.collaborators"
        )
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        EventsConsumer.open_sockets += 1
        self.counted = True
        await self.accept()
        expires_at = self.scope.get("jwt_expires_at")
        if expires_at is not None:
            delay = max(0, expires_at - time.time())
            self.expiry_task = asyncio.create_task(self._close_when_token_expires(delay))

    async def disconnect(self, close_code):
        if getattr(self, "counted", False):
            EventsConsumer.open_sockets -= 1
            self.counted = False
        expiry_task = getattr(self, "expiry_task", None)
        if expiry_task:
            expiry_task.cancel()
        group_name = getattr(self, "group_name", None)
        if group_name:
            await self.channel_layer.group_discard(group_name, self.channel_name)

    async def _close_when_token_expires(self, delay):
        await asyncio.sleep(delay)
        await self.close(code=4401)

    async def receive(self, text_data=None, bytes_data=None):
        await self.close(code=4400)

    async def realtime_event(self, event):
        await self.send(text_data=json.dumps(event["payload"]))
