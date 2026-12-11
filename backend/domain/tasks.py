from core.errors import DomainError

from domain import rounds


def run(conn,kind,payload):
    if kind!=rounds.TASK:
        raise DomainError(422,"Unknown rubbing dictionary task")
    return rounds.execute(conn,payload["round_id"])
