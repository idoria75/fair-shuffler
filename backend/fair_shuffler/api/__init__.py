from fastapi import Request

from fair_shuffler.context import AppContext


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx
