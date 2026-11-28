from flask import Flask, Response, g

from gestaolegal.database.session import close_session
from gestaolegal.utils.request_context import RequestContext


def register_handlers(app: Flask):
    @app.after_request
    def desfazer_em_erro(response: Response) -> Response:  # pyright: ignore[reportUnusedFunction]
        # Exceção tratada por errorhandler chega ao teardown como None, e o
        # teardown faria commit da escrita parcial de uma resposta de erro.
        if response.status_code >= 400 and "db_session" in g:
            g.db_session.rollback()
        return response

    @app.teardown_appcontext
    def teardown_db(exception: BaseException | None):  # pyright: ignore[reportUnusedFunction]
        close_session(exception)
        RequestContext.clear()

    return app
