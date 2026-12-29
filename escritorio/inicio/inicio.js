const error = new URLSearchParams(location.search).get("error");
if (error) {
  document.getElementById("abriendo").hidden = true;
  document.getElementById("mensaje").textContent = error;
  document.getElementById("fallo").hidden = false;
}
