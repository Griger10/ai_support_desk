[group("lint-and-format")]
@backend-format:
    cd backend && VIRTUAL_ENV= uv run ruff format
    cd backend && VIRTUAL_ENV= uv run ruff check --fix
    cd backend && VIRTUAL_ENV= uv run mypy --no-incremental


[group("test")]
@backend-test:
    cd backend && VIRTUAL_ENV= uv run pytest tests -v

[group("deploy")]
@up-backend-compose:
    docker compose up -d --build

[group("deploy")]
@down-backend-compose:
    docker compose down

[group("deploy")]
@build-backend-image:
    docker build -t ai-support-desk:local backend

[group("deploy")]
@up-backend-swarm: build-backend-image
    docker stack deploy -c docker-compose.swarm.yml ai-support-desk

[group("deploy")]
@down-backend-swarm:
    docker stack rm ai-support-desk
