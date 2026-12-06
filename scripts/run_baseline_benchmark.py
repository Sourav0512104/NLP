import requests


def main() -> None:
    response = requests.post(
        "http://127.0.0.1:8000/api/benchmark/baseline",
        timeout=600,
    )
    print(response.status_code)
    print(response.text)


if __name__ == "__main__":
    main()
