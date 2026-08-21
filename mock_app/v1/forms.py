from __future__ import annotations

from decimal import Decimal

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DecimalField,
    IntegerField,
    PasswordField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    NumberRange,
    Optional,
)


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=1, max=120)])
    remember = BooleanField("Remember me")
    submit = SubmitField("Sign in")


class RegisterForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    first_name = StringField("First name", validators=[DataRequired(), Length(max=60)])
    last_name = StringField("Last name", validators=[DataRequired(), Length(max=60)])
    password = PasswordField(
        "Password", validators=[DataRequired(), Length(min=6, max=120)]
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Create account")


class ProfileForm(FlaskForm):
    first_name = StringField("First name", validators=[DataRequired(), Length(max=60)])
    last_name = StringField("Last name", validators=[DataRequired(), Length(max=60)])
    submit = SubmitField("Save changes")


class CheckoutForm(FlaskForm):
    shipping_full_name = StringField("Full name", validators=[DataRequired(), Length(max=120)])
    shipping_address = StringField("Address", validators=[DataRequired(), Length(max=200)])
    shipping_city = StringField("City", validators=[DataRequired(), Length(max=80)])
    shipping_zip = StringField("ZIP / Postal code", validators=[DataRequired(), Length(max=20)])
    shipping_country = StringField("Country", validators=[DataRequired(), Length(max=80)])
    card_number = StringField(
        "Card number", validators=[DataRequired(), Length(min=12, max=19)]
    )
    card_expiry = StringField("Expiry (MM/YY)", validators=[DataRequired(), Length(min=5, max=5)])
    card_cvv = StringField("CVV", validators=[DataRequired(), Length(min=3, max=4)])
    submit = SubmitField("Place order")


class ProductForm(FlaskForm):
    sku = StringField("SKU", validators=[DataRequired(), Length(max=40)])
    name = StringField("Name", validators=[DataRequired(), Length(max=120)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=2000)])
    price = DecimalField(
        "Price",
        validators=[DataRequired(), NumberRange(min=Decimal("0.00"))],
        places=2,
    )
    stock = IntegerField("Stock", validators=[DataRequired(), NumberRange(min=0)])
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save")
