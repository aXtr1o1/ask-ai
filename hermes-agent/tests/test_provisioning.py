
import argparse
import json
import sys
from app.provisioning import provision_user_agent



def main():
    parser = argparse.ArgumentParser(
        description="Test ASK-AI tenant provisioning"
    )
    parser.add_argument(
        "--user-id",
        type=int,
        required=True,
        help="User ID to provision",
    )

    args = parser.parse_args()

    if args.user_id <= 0:
        parser.error("user-id must be positive")

    print("=" * 55)
    print("ASK-AI TENANT PROVISIONING TEST")
    print("=" * 55)

    try:
        result = provision_user_agent(args.user_id)

        print("\nPROVISIONING RESULT")
        print(json.dumps(result, indent=2, default=str))

        print("\nSUCCESS: Provisioning completed")
        return 0

    except Exception as exc:
        print(
            f"\nFAILED: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
