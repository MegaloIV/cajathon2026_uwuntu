# Frontend en Cloud Run: nginx con el build de Vite (dist/). La imagen la arma
# deploy/cloudrun/desplegar.sh, que compila el frontend con la URL de la API.
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY dist /usr/share/nginx/html
EXPOSE 8080
