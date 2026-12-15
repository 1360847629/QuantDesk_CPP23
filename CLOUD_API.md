# QuantDesk cloud API

Run from the repository root using Docker.

```sh
docker build -f Dockerfile.cloud -t quantdesk .
docker run --rm -p 127.0.0.1:8080:8080 quantdesk
```

Open http://127.0.0.1:8080/docs or run this in another terminal.

```sh
curl http://127.0.0.1:8080/api/health
curl http://127.0.0.1:8080/calculate --json '{"mode":"Bonds","values":[5,5,10]}'
```

The equal coupon and yield should give a price of 100. FastAPI sends requests to the loopback Python gRPC service, which calls the compiled C++ extension for pricing. The health check independently checks a zero-coupon price. Use the same input ordering as the dashboard for Bonds, Options, Risk, Curve, POV and Execution. Supply vectors as comma-separated strings. Requests require Content-Length and at most 16 KiB. Limit each vector to 256 entries and 2048 characters.

For a free on-demand demo, select this branch and render.yaml in Render Blueprints. Verify the free plan before creation. Stop if payment is required. Check /api/health and /docs on the assigned HTTPS URL. Free instances sleep when idle. Automatic deployment is disabled. Remove the service in Render to retire the demo.

This stateless demo has no storage or broker access. The full local application, file uploads and gRPC port are private. The API allows browser requests from the existing Pages origin. CORS is not authentication. Add access controls, rate limits and monitoring before production use. The existing website continues computing locally until a hosted URL is verified.
