from flask import Flask, jsonify, render_template, request, Response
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
    sale_vat_rate = db.Column(db.Numeric(5, 2), nullable=False, default=0)  # %

    # Compra
    purchase_unit = db.Column(db.String(20), default="un")  # kg/un/lt
    purchase_price_ex_vat = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    purchase_vat_rate = db.Column(db.Numeric(5, 2), nullable=False, default=0)  # %

    # Stock (quantidade atual)
    stock_qty = db.Column(db.Numeric(12, 3), nullable=False, default=0)

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    @staticmethod
    def _price_inc_vat(price_ex_vat: float, vat_rate: float) -> float:
        return float(price_ex_vat) * (1.0 + (float(vat_rate) / 100.0))

    def to_dict(self):
        sale_ex = float(self.sale_price_ex_vat or 0)
        sale_vat = float(self.sale_vat_rate or 0)
        pur_ex = float(self.purchase_price_ex_vat or 0)
        pur_vat = float(self.purchase_vat_rate or 0)
        stock = float(self.stock_qty or 0)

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

            "stock_qty": round(stock, 3),
        }

# -------------------- Sales --------------------
class Sale(db.Model):
    __tablename__ = "sales"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, index=True, nullable=False)

    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False)
    customer = db.relationship("Customer")

    sale_date = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    total_ex_vat = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    total_vat = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    total_inc_vat = db.Column(db.Numeric(12, 2), nullable=False, default=0)

    # Foto (guardada na BD)
    photo_mime = db.Column(db.String(50), default="")     # ex: image/jpeg
    photo_blob = db.Column(db.LargeBinary, nullable=True) # bytes da imagem

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "code": self.code,
            "customer_id": self.customer_id,
            "customer_name": self.customer.name if self.customer else "",
            "sale_date": self.sale_date.isoformat() if self.sale_date else None,
            "total_ex_vat": float(self.total_ex_vat or 0),
            "total_vat": float(self.total_vat or 0),
            "total_inc_vat": float(self.total_inc_vat or 0),
            "has_photo": True if self.photo_blob else False,
            "photo_mime": self.photo_mime or "",
        }

class SaleLine(db.Model):
    __tablename__ = "sale_lines"

    id = db.Column(db.Integer, primary_key=True)

    sale_id = db.Column(db.Integer, db.ForeignKey("sales.id"), nullable=False)
    sale = db.relationship(
        "Sale",
        backref=db.backref("lines", lazy=True, cascade="all, delete-orphan")
    )

    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    product = db.relationship("Product")

    qty = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    unit = db.Column(db.String(20), default="un")

    unit_price_ex_vat = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    vat_rate = db.Column(db.Numeric(5, 2), nullable=False, default=0)

    line_total_ex_vat = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    line_total_inc_vat = db.Column(db.Numeric(12, 2), nullable=False, default=0)

    # Foto por linha (guardada na BD)
    photo_mime = db.Column(db.String(50), default="")
    photo_blob = db.Column(db.LargeBinary, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "sale_id": self.sale_id,
            "product_id": self.product_id,
            "product_name": self.product.name if self.product else "",
            "qty": float(self.qty or 0),
            "unit": self.unit or "",
            "unit_price_ex_vat": float(self.unit_price_ex_vat or 0),
            "vat_rate": float(self.vat_rate or 0),
            "line_total_ex_vat": float(self.line_total_ex_vat or 0),
            "line_total_inc_vat": float(self.line_total_inc_vat or 0),

            "has_photo": True if self.photo_blob else False,
            "photo_mime": self.photo_mime or "",
        }

def next_sale_code():
    last = db.session.query(Sale).order_by(Sale.id.desc()).first()
    if not last or not last.code or not last.code.startswith("V"):
        return "V000001"
    try:
        n = int(last.code[1:])
    except Exception:
        n = 0
    return f"V{n+1:06d}"

# -------------------- Helpers --------------------
def to_float(x, default=0.0):
    try:
        return float(x)
    except Exception:
        return default


# -------------------- Pages --------------------
@app.get("/")
@app.get("/customers")
def customers_page():
    return render_template("customers.html", title="Clientes")


@app.get("/products")
def products_page():
    return render_template("products.html", title="Artigos")

@app.get("/sales")
def sales_page():
    return render_template("sales.html", title="Vendas")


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

    sale_price_ex_vat = max(0.0, to_float(data.get("sale_price_ex_vat"), 0.0))
    sale_vat_rate = max(0.0, to_float(data.get("sale_vat_rate"), 0.0))

    purchase_price_ex_vat = max(0.0, to_float(data.get("purchase_price_ex_vat"), 0.0))
    purchase_vat_rate = max(0.0, to_float(data.get("purchase_vat_rate"), 0.0))

    stock_qty = max(0.0, to_float(data.get("stock_qty"), 0.0))

    p = Product(
        name=name,

        sale_unit=sale_unit,
        sale_price_ex_vat=sale_price_ex_vat,
        sale_vat_rate=sale_vat_rate,

        purchase_unit=purchase_unit,
        purchase_price_ex_vat=purchase_price_ex_vat,
        purchase_vat_rate=purchase_vat_rate,

        stock_qty=stock_qty,
    )

    db.session.add(p)
    db.session.commit()
    return jsonify(p.to_dict()), 201

# -------------------- Sales API --------------------
@app.post("/api/sale-lines/<int:line_id>/photo")
def api_sale_line_upload_photo(line_id):
    ln = db.session.get(SaleLine, line_id)
    if not ln:
        return jsonify({"error": "Linha não encontrada."}), 404

    if "photo" not in request.files:
        return jsonify({"error": "Envie o ficheiro no campo 'photo'."}), 400

    f = request.files["photo"]
    if not f or not f.filename:
        return jsonify({"error": "Ficheiro inválido."}), 400

    mimetype = (f.mimetype or "").lower()
    allowed = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
    if mimetype not in allowed:
        return jsonify({"error": f"Formato inválido: {mimetype}."}), 400

    data = f.read()
    if not data:
        return jsonify({"error": "Ficheiro vazio."}), 400

    if len(data) > 5 * 1024 * 1024:
        return jsonify({"error": "Imagem muito grande (máx 5MB)."}), 400

    ln.photo_mime = mimetype
    ln.photo_blob = data
    db.session.commit()

    return jsonify(ln.to_dict()), 200


@app.get("/api/sale-lines/<int:line_id>/photo")
def api_sale_line_get_photo(line_id):
    ln = db.session.get(SaleLine, line_id)
    if not ln or not ln.photo_blob:
        return jsonify({"error": "Foto não encontrada."}), 404
    return Response(ln.photo_blob, mimetype=(ln.photo_mime or "application/octet-stream"))
@app.post("/api/sales/<int:sale_id>/photo")
def api_sales_upload_photo(sale_id):
    s = db.session.get(Sale, sale_id)
    if not s:
        return jsonify({"error": "Venda não encontrada."}), 404

    if "photo" not in request.files:
        return jsonify({"error": "Envie o ficheiro no campo 'photo'."}), 400

    f = request.files["photo"]
    if not f or not f.filename:
        return jsonify({"error": "Ficheiro inválido."}), 400

    mimetype = (f.mimetype or "").lower()
    allowed = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
    if mimetype not in allowed:
        return jsonify({"error": f"Formato inválido: {mimetype}."}), 400

    data = f.read()
    if not data:
        return jsonify({"error": "Ficheiro vazio."}), 400

    # limite (ajusta se quiseres)
    if len(data) > 5 * 1024 * 1024:
        return jsonify({"error": "Imagem muito grande (máx 5MB)."}), 400

    s.photo_mime = mimetype
    s.photo_blob = data
    db.session.commit()
    return jsonify(s.to_dict()), 200

@app.get("/api/sales")
def api_sales_list():
    rows = db.session.query(Sale).order_by(Sale.id.desc()).all()
    return jsonify([s.to_dict() for s in rows])

@app.get("/api/sales/<int:sale_id>")
def api_sales_get(sale_id):
    s = db.session.get(Sale, sale_id)
    if not s:
        return jsonify({"error": "Venda não encontrada."}), 404

    data = s.to_dict()
    data["lines"] = [ln.to_dict() for ln in (s.lines or [])]
    return jsonify(data)

@app.get("/api/sales/<int:sale_id>/photo")
def api_sales_get_photo(sale_id):
    s = db.session.get(Sale, sale_id)
    if not s or not s.photo_blob:
        return jsonify({"error": "Foto não encontrada."}), 404
    return Response(s.photo_blob, mimetype=(s.photo_mime or "application/octet-stream"))

@app.post("/api/sales")
def api_sales_create():
    data = request.get_json(force=True) or {}

    customer_id = data.get("customer_id")
    try:
        customer_id = int(customer_id)
    except Exception:
        customer_id = 0

    if not customer_id:
        return jsonify({"error": "Selecione um cliente."}), 400

    c = db.session.get(Customer, customer_id)
    if not c:
        return jsonify({"error": "Cliente não encontrado."}), 404

    lines_in = data.get("lines") or []
    if not isinstance(lines_in, list) or len(lines_in) == 0:
        return jsonify({"error": "Adicione pelo menos uma linha."}), 400

    # criar venda
    s = Sale(
        code=next_sale_code(),
        customer_id=customer_id,
        sale_date=datetime.utcnow(),
    )
    db.session.add(s)
    db.session.flush()  # para ter s.id

    total_ex = 0.0
    total_inc = 0.0

    # valida e cria linhas + baixa stock
    for li in lines_in:
        try:
            product_id = int(li.get("product_id") or 0)
        except Exception:
            product_id = 0

        if not product_id:
            return jsonify({"error": "Linha com produto inválido."}), 400

        p = db.session.get(Product, product_id)
        if not p:
            return jsonify({"error": f"Produto {product_id} não encontrado."}), 404

        qty = to_float(li.get("qty"), 0.0)
        if qty <= 0:
            return jsonify({"error": f"Quantidade inválida no produto {p.name}."}), 400

        unit = (li.get("unit") or p.sale_unit or "un").strip()
        unit_price_ex = to_float(li.get("unit_price_ex_vat"), float(p.sale_price_ex_vat or 0))
        vat_rate = to_float(li.get("vat_rate"), float(p.sale_vat_rate or 0))

        line_ex = round(qty * unit_price_ex, 2)
        line_inc = round(line_ex * (1.0 + vat_rate / 100.0), 2)

        # ⬇⬇⬇ PERMITIR STOCK NEGATIVO (sem if de stock!) ⬇⬇⬇
        current_stock = float(p.stock_qty or 0)
        new_stock = current_stock - float(qty)
        p.stock_qty = new_stock

        ln = SaleLine(
            sale_id=s.id,
            product_id=p.id,
            qty=qty,
            unit=unit,
            unit_price_ex_vat=unit_price_ex,
            vat_rate=vat_rate,
            line_total_ex_vat=line_ex,
            line_total_inc_vat=line_inc,
        )
        db.session.add(ln)

        total_ex += line_ex
        total_inc += line_inc

    total_vat = round(total_inc - total_ex, 2)

    s.total_ex_vat = round(total_ex, 2)
    s.total_vat = total_vat
    s.total_inc_vat = round(total_inc, 2)

    db.session.commit()

    out = s.to_dict()
    out["lines"] = [ln.to_dict() for ln in s.lines]
    return jsonify(out), 201


@app.post("/api/products/<int:product_id>/stock_adjust")
def api_products_stock_adjust(product_id):
    """
    body: { "delta": +5 } ou { "delta": -2.5 }
    """
    p = db.session.get(Product, product_id)
    if not p:
        return jsonify({"error": "Artigo não encontrado."}), 404

    data = request.get_json(force=True) or {}
    delta = to_float(data.get("delta"), 0.0)

    current = float(p.stock_qty or 0)
    new_qty = current + float(delta)
    if new_qty < 0:
        new_qty = 0

    p.stock_qty = new_qty
    db.session.commit()
    return jsonify(p.to_dict()), 200


@app.delete("/api/products/<int:product_id>")
def api_products_delete(product_id):
    p = db.session.get(Product, product_id)
    if not p:
        return jsonify({"error": "Artigo não encontrado."}), 404

    db.session.delete(p)
    db.session.commit()
    return jsonify({"ok": True}), 200


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(host="0.0.0.0", port=5000, debug=True)