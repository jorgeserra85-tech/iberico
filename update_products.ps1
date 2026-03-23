# update_products.ps1
$ErrorActionPreference = "Stop"

Set-Location "C:\Users\Utilizador\Desktop\IBERICO_NOVO"

New-Item -ItemType Directory -Force templates | Out-Null
New-Item -ItemType Directory -Force static\js | Out-Null

# 1) app.py (Clientes + Artigos com venda/compra)
@'
from flask import Flask, jsonify, render_template, request
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///app.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

# -------------------- Customers --------------------
class Customer(db.Model):
    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, index=True)
    name = db.Column(db.String(200), nullable=False)

    address = db.Column(db.String(300), default="")
    phone = db.Column(db.String(50), default="")
    mobile = db.Column(db.String(50), default="")
    email = db.Column(db.String(200), default="")
    route_day = db.Column(db.String(20), default="")

    payment_terms_days = db.Column(db.Integer, nullable=False, default=30)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "address": self.address or "",
            "phone": self.phone or "",
            "mobile": self.mobile or "",
            "email": self.email or "",
            "route_day": self.route_day or "",
            "payment_terms_days": self.payment_terms_days,
        }

def next_customer_code():
    last = db.session.query(Customer).order_by(Customer.id.desc()).first()
    if not last or not last.code or not last.code.startswith("C"):
        return "C000001"
    try:
        n = int(last.code[1:])
    except Exception:
        n = 0
    return f"C{n+1:06d}"

# -------------------- Products --------------------
class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)

    # Venda
    sale_unit = db.Column(db.String(20), default="un")  # kg/un/lt
    sale_price_ex_vat = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    sale_vat_rate = db.Column(db.Numeric(5, 2), nullable=False, default=0)  # percentagem

    # Compra
    purchase_unit = db.Column(db.String(20), default="un")  # kg/un/lt
    purchase_price_ex_vat = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    purchase_vat_rate = db.Column(db.Numeric(5, 2), nullable=False, default=0)

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    @staticmethod
    def _price_inc_vat(price_ex_vat: float, vat_rate: float) -> float:
        return float(price_ex_vat) * (1.0 + (float(vat_rate) / 100.0))

    def to_dict(self):
        sale_ex = float(self.sale_price_ex_vat or 0)
        sale_vat = float(self.sale_vat_rate or 0)
        pur_ex = float(self.purchase_price_ex_vat or 0)
        pur_vat = float(self.purchase_vat_rate or 0)

        return {
            "id": self.id,
            "name": self.name,

            "sale_unit": self.sale_unit or "",
            "sale_price_ex_vat": sale_ex,
            "sale_vat_rate": sale_vat,
            "sale_price_inc_vat": round(self._price_inc_vat(sale_ex, sale_vat), 2),

            "purchase_unit": self.purchase_unit or "",
            "purchase_price_ex_vat": pur_ex,
            "purchase_vat_rate": pur_vat,
            "purchase_price_inc_vat": round(self._price_inc_vat(pur_ex, pur_vat), 2),
        }

# -------------------- Pages --------------------
@app.get("/")
@app.get("/customers")
def customers_page():
    return render_template("customers.html", title="Clientes")

@app.get("/products")
def products_page():
    return render_template("products.html", title="Artigos")

# -------------------- Customers API --------------------
@app.get("/api/customers")
def api_customers_list():
    rows = db.session.query(Customer).order_by(Customer.id.desc()).all()
    return jsonify([c.to_dict() for c in rows])

@app.post("/api/customers")
def api_customers_create():
    data = request.get_json(force=True) or {}

    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Preencha o Nome."}), 400

    try:
        payment_terms_days = int(data.get("payment_terms_days") or 0)
        if payment_terms_days < 0:
            payment_terms_days = 0
    except Exception:
        payment_terms_days = 0

    c = Customer(
        code=next_customer_code(),
        name=name,
        address=(data.get("address") or "").strip(),
        phone=(data.get("phone") or "").strip(),
        mobile=(data.get("mobile") or "").strip(),
        email=(data.get("email") or "").strip(),
        route_day=(data.get("route_day") or "").strip(),
        payment_terms_days=payment_terms_days,
    )
    db.session.add(c)
    db.session.commit()
    return jsonify(c.to_dict()), 201

# -------------------- Products API --------------------
@app.get("/api/products")
def api_products_list():
    rows = db.session.query(Product).order_by(Product.id.desc()).all()
    return jsonify([p.to_dict() for p in rows])

@app.post("/api/products")
def api_products_create():
    data = request.get_json(force=True) or {}

    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Preencha o Nome do artigo."}), 400

    sale_unit = (data.get("sale_unit") or "un").strip()
    purchase_unit = (data.get("purchase_unit") or "un").strip()

    def to_float(x, default=0.0):
        try:
            return float(x)
        except Exception:
            return default

    sale_price_ex_vat = max(0.0, to_float(data.get("sale_price_ex_vat"), 0.0))
    sale_vat_rate = max(0.0, to_float(data.get("sale_vat_rate"), 0.0))

    purchase_price_ex_vat = max(0.0, to_float(data.get("purchase_price_ex_vat"), 0.0))
    purchase_vat_rate = max(0.0, to_float(data.get("purchase_vat_rate"), 0.0))

    p = Product(
        name=name,

        sale_unit=sale_unit,
        sale_price_ex_vat=sale_price_ex_vat,
        sale_vat_rate=sale_vat_rate,

        purchase_unit=purchase_unit,
        purchase_price_ex_vat=purchase_price_ex_vat,
        purchase_vat_rate=purchase_vat_rate,
    )

    db.session.add(p)
    db.session.commit()
    return jsonify(p.to_dict()), 201

if __name__ == "__main__":
    with app.app_context():
        db.create_all()

    app.run(host="0.0.0.0", port=5000, debug=True)
'@ | Set-Content -Encoding UTF8 .\app.py

# 2) templates/products.html
@'
{% extends "layout.html" %}
{% block content %}
<div class="bg-white rounded shadow-sm p-3">
  <h2 class="h5">Artigos</h2>

  <div class="row g-2 mb-3">
    <div class="col-md-6">
      <label class="form-label">Pesquisar (filtrar por nome)</label>
      <input id="p_filter" class="form-control" placeholder="Ex.: presunto">
    </div>
    <div class="col-md-6 d-flex align-items-end">
      <button class="btn btn-outline-secondary" type="button" onclick="Products.clearFilter()">Limpar filtro</button>
    </div>
  </div>

  <div class="card">
    <div class="card-header">Adicionar artigo</div>
    <div class="card-body">

      <div class="row g-2">
        <div class="col-md-6">
          <label class="form-label">Nome</label>
          <input id="p_name" class="form-control" placeholder="Produto X">
        </div>
      </div>

      <hr>

      <div class="row g-2">
        <div class="col-12"><strong>Preços de venda</strong></div>

        <div class="col-md-2">
          <label class="form-label">Unidade</label>
          <select id="p_sale_unit" class="form-select">
            <option value="kg">kg</option>
            <option value="un" selected>un</option>
            <option value="lt">litro</option>
          </select>
        </div>

        <div class="col-md-3">
          <label class="form-label">Preço s/IVA</label>
          <input id="p_sale_ex" class="form-control" type="number" step="0.01" value="0">
        </div>

        <div class="col-md-2">
          <label class="form-label">IVA%</label>
          <input id="p_sale_vat" class="form-control" type="number" step="0.01" value="0">
        </div>

        <div class="col-md-3">
          <label class="form-label">Preço c/IVA</label>
          <input id="p_sale_inc" class="form-control" disabled>
        </div>
      </div>

      <hr>

      <div class="row g-2">
        <div class="col-12"><strong>Preços de compra</strong></div>

        <div class="col-md-2">
          <label class="form-label">Unidade</label>
          <select id="p_purchase_unit" class="form-select">
            <option value="kg">kg</option>
            <option value="un" selected>un</option>
            <option value="lt">litro</option>
          </select>
        </div>

        <div class="col-md-3">
          <label class="form-label">Preço s/IVA</label>
          <input id="p_purchase_ex" class="form-control" type="number" step="0.01" value="0">
        </div>

        <div class="col-md-2">
          <label class="form-label">IVA%</label>
          <input id="p_purchase_vat" class="form-control" type="number" step="0.01" value="0">
        </div>

        <div class="col-md-3">
          <label class="form-label">Preço c/IVA</label>
          <input id="p_purchase_inc" class="form-control" disabled>
        </div>
      </div>

      <div class="mt-3 d-flex gap-2 align-items-center">
        <button class="btn btn-primary" type="button" onclick="Products.create()">Adicionar</button>
        <div id="products_msg" class="small"></div>
      </div>

    </div>
  </div>

  <hr>

  <table class="table table-sm align-middle">
    <thead>
      <tr>
        <th>Nome</th>

        <th>Venda (un)</th>
        <th class="text-end">Venda s/IVA</th>
        <th class="text-end">IVA%</th>
        <th class="text-end">Venda c/IVA</th>

        <th>Compra (un)</th>
        <th class="text-end">Compra s/IVA</th>
        <th class="text-end">IVA%</th>
        <th class="text-end">Compra c/IVA</th>
      </tr>
    </thead>
    <tbody id="products_tbody"></tbody>
  </table>
</div>
{% endblock %}

{% block scripts %}
<script src="{{ url_for('static', filename='js/products.js', v='20260322') }}"></script>
<script>Products.init();</script>
{% endblock %}
'@ | Set-Content -Encoding UTF8 .\templates\products.html

# 3) static/js/products.js
@'
async function apiGet(url) {
  const r = await fetch(url);
  const data = await r.json();
  if (!r.ok) throw new Error(data?.error || "Erro no pedido.");
  return data;
}

async function apiPost(url, body) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data?.error || "Erro no pedido.");
  return data;
}

function toNum(x) {
  const n = Number(x);
  return Number.isFinite(n) ? n : 0;
}

function priceIncVat(ex, vatRate) {
  return toNum(ex) * (1 + toNum(vatRate) / 100);
}

const Products = {
  all: [],

  msg(text, kind = "muted") {
    const el = document.getElementById("products_msg");
    if (!el) return;

    el.className = "small";
    if (kind === "success") el.className += " text-success";
    else if (kind === "danger") el.className += " text-danger";
    else el.className += " text-muted";

    el.textContent = text || "";
  },

  _readForm() {
    const sale_ex = toNum(document.getElementById("p_sale_ex").value);
    const sale_vat = toNum(document.getElementById("p_sale_vat").value);
    const purchase_ex = toNum(document.getElementById("p_purchase_ex").value);
    const purchase_vat = toNum(document.getElementById("p_purchase_vat").value);

    return {
      name: document.getElementById("p_name").value.trim(),

      sale_unit: document.getElementById("p_sale_unit").value,
      sale_price_ex_vat: sale_ex,
      sale_vat_rate: sale_vat,

      purchase_unit: document.getElementById("p_purchase_unit").value,
      purchase_price_ex_vat: purchase_ex,
      purchase_vat_rate: purchase_vat,
    };
  },

  _clearForm() {
    document.getElementById("p_name").value = "";
    document.getElementById("p_sale_unit").value = "un";
    document.getElementById("p_sale_ex").value = "0";
    document.getElementById("p_sale_vat").value = "0";
    document.getElementById("p_purchase_unit").value = "un";
    document.getElementById("p_purchase_ex").value = "0";
    document.getElementById("p_purchase_vat").value = "0";
    this._recalc();
  },

  _recalc() {
    const saleEx = toNum(document.getElementById("p_sale_ex").value);
    const saleVat = toNum(document.getElementById("p_sale_vat").value);
    document.getElementById("p_sale_inc").value = priceIncVat(saleEx, saleVat).toFixed(2);

    const purEx = toNum(document.getElementById("p_purchase_ex").value);
    const purVat = toNum(document.getElementById("p_purchase_vat").value);
    document.getElementById("p_purchase_inc").value = priceIncVat(purEx, purVat).toFixed(2);
  },

  async load() {
    this.all = await apiGet("/api/products");
    this.render();
  },

  render() {
    const filter = (document.getElementById("p_filter").value || "").trim().toLowerCase();
    const rows = filter
      ? this.all.filter(p => (p.name || "").toLowerCase().includes(filter))
      : this.all;

    const tb = document.getElementById("products_tbody");
    tb.innerHTML = "";

    for (const p of rows) {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${p.name ?? ""}</td>

        <td>${p.sale_unit ?? ""}</td>
        <td class="text-end">${(p.sale_price_ex_vat ?? 0).toFixed(2)}</td>
        <td class="text-end">${(p.sale_vat_rate ?? 0).toFixed(2)}</td>
        <td class="text-end">${(p.sale_price_inc_vat ?? 0).toFixed(2)}</td>

        <td>${p.purchase_unit ?? ""}</td>
        <td class="text-end">${(p.purchase_price_ex_vat ?? 0).toFixed(2)}</td>
        <td class="text-end">${(p.purchase_vat_rate ?? 0).toFixed(2)}</td>
        <td class="text-end">${(p.purchase_price_inc_vat ?? 0).toFixed(2)}</td>
      `;
      tb.appendChild(tr);
    }
  },

  clearFilter() {
    document.getElementById("p_filter").value = "";
    this.render();
  },

  async create() {
    this.msg("");
    const body = this._readForm();

    if (!body.name) {
      this.msg("Preencha o Nome do artigo.", "danger");
      return;
    }

    try {
      await apiPost("/api/products", body);
      this.msg("Artigo criado com sucesso.", "success");
      this._clearForm();
      await this.load();
    } catch (e) {
      this.msg(e.message || "Erro ao criar artigo.", "danger");
      console.error(e);
    }
  },

  init() {
    ["p_sale_ex", "p_sale_vat", "p_purchase_ex", "p_purchase_vat"].forEach(id => {
      document.getElementById(id).addEventListener("input", () => this._recalc());
    });

    document.getElementById("p_filter").addEventListener("input", () => this.render());

    this._recalc();
    this.load();
  }
};
'@ | Set-Content -Encoding UTF8 .\static\js\products.js

Write-Host "OK: app.py, templates/products.html, static/js/products.js atualizados."
Write-Host "Agora apaga a BD (app.db) e corre python app.py"