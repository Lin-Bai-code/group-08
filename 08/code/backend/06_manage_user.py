"""Trusted Linux local user lifecycle administration."""
import json
from mongo_config import connect, parser, select_database
from users import set_user_status
from presentation import public
from errors import BusinessError

if __name__ == "__main__":
    cli = parser("停用或恢复用户，保留历史帖子")
    cli.add_argument("action", choices=("deactivate", "activate"))
    cli.add_argument("user_id")
    cli.add_argument("--confirm-db", required=True)
    args = cli.parse_args()
    if args.confirm_db != args.db:
        cli.error("--confirm-db 必须与目标库一致")
    try:
        with connect() as client:
            result = set_user_status(select_database(client, args.db), args.user_id,
                                     args.action == "activate")
            print(json.dumps(public(result), ensure_ascii=False, indent=2))
    except BusinessError as error:
        cli.exit(1, str(error) + "\n")
