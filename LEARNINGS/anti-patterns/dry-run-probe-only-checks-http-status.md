# A dry-run verifier must check the execution envelope

An HTTP 2xx only confirms delivery. Send a valid request with unique probe IDs and verify the negotiated outcome, dry-run marker and explicit usage.
SDK #337 exposed missing required IDs and false passes for failed or incomplete 200 replies across FastAPI and Express.
