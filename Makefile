DC := docker compose

.PHONY: up down logs ps build reset config

up:         ## Build and start the whole stack, waiting until it is healthy
	$(DC) up -d --build --wait

down:       ## Stop the stack and keep its data
	$(DC) down

logs:       ## Follow all logs
	$(DC) logs -f --tail=100

ps:         ## Show service status
	$(DC) ps

build:      ## Build images without starting them
	$(DC) build

config:     ## Validate the compose file
	$(DC) config -q

reset:      ## Stop the stack and DELETE its data volumes
	$(DC) down -v
