
import argparse
import json

from app.provisioning import (
    inspect_database_user,
    provision_database_user,
)


def main():
    parser = argparse.ArgumentParser(
        description="ASK-AI PostgreSQL user provisioning"
    )

    parser.add_argument(
        "--user-id",
        type=int,
        required=True,
        help="NanoSoft user ID",
    )

    parser.add_argument(
        "--inspect",
        action="store_true",
        help="Inspect existing role and schema without changes",
    )

    args = parser.parse_args()

    if args.inspect:
        result = inspect_database_user(args.user_id)
    else:
        result = provision_database_user(args.user_id)

    # Never expose the generated database password in stdout.
    result.pop("password", None)

    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
