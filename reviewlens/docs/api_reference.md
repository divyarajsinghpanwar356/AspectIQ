# AspectIQ REST API Reference

Interactive Swagger documentation is available at `http://127.0.0.1:8000/docs` when the backend is running.

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service health, active LLM provider, and model name |
| `POST` | `/api/products` | Create a new product (`name`, `category`) |
| `GET` | `/api/products` | List all products with review and aspect counts |
| `GET` | `/api/products/{id}` | Get one product summary |
| `POST` | `/api/products/{id}/reviews/upload` | Upload CSV (`review_text`, optional `rating`, `source`) and return cleaning report |
| `GET` | `/api/products/{id}/reviews` | List cleaned reviews for a product |
| `POST` | `/api/products/{id}/analyze` | Start background extraction (`reprocess=false` by default) |
| `GET` | `/api/products/{id}/analysis/status` | Poll extraction progress, tokens, latency, and estimated cost |
| `GET` | `/api/products/{id}/insights` | Aspect percentages, net sentiment scores, and top evidence quotes |
| `GET` | `/api/products/{id}/aspects/{aspect}/reviews` | Drill-down reviews with verified evidence quotes |
| `GET` | `/api/compare?product_ids=1,2,3` | Side-by-side aspect comparison and per-aspect winners |
| `POST` | `/api/evaluation/run` | Compare LLM vs Gold Labels vs VADER baseline |
| `GET` | `/api/evaluation/report` | Retrieve latest saved evaluation report |
