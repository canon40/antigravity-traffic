# -*- coding: utf-8 -*-
"""호환 shim -> app.publish.blogger_api"""
from __future__ import annotations
from app.publish.blogger_api import *  # noqa: F403
from app.publish.blogger_api import (  # noqa: F401
    _client_secrets_path,
    _token_path,
    get_blogger_credentials,
    get_blogger_service,
    publish_blogger_post,
    publish_from_article,
    publish_html,
    resolve_blog_id,
)
