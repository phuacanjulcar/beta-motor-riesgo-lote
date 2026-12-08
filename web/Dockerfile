# La web se compila fuera de Docker (npm run build → web/dist) para no descargar Node ni
# paquetes npm durante la construcción; aquí solo se sirve con nginx.
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY dist /usr/share/nginx/html
EXPOSE 80
