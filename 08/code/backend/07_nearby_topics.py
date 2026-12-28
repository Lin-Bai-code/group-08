"""Read-only nearby topic demonstration. Run from the Linux repository root."""

import json
from analytics import nearby_topics
from mongo_config import connect, parser, select_database


def main():
    cli = parser("附近作者的历史热门话题，按作者当前位置统计")
    cli.add_argument("--longitude", type=float, default=116.4074)
    cli.add_argument("--latitude", type=float, default=39.9042)
    cli.add_argument("--radius", type=float, default=5000)
    cli.add_argument("--limit", type=int, default=10)
    args = cli.parse_args()
    with connect() as client:
        result = nearby_topics(
            select_database(client, args.db),
            args.longitude,
            args.latitude,
            args.radius,
            args.limit,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
