from dataclasses import dataclass
import re
from decimal import Decimal, localcontext
import context
import math
from scinot import SciNot
from biginteger import BigInt

SUPPORTED_ROUNDING = {
    "down",
    "up",
    "half_up",
    "half_down",
    "half_even",
    "ceiling",
    "floor",
}

@dataclass(frozen=True)
class BigDecimal:
    # value = sign * coefficient * 10**exponent
    sign: int
    coefficient: int
    exponent: int

    def __post_init__(self):
        if self.sign not in (-1, 0, 1):
            raise ValueError("sign must be -1, 0, or 1")
        if self.coefficient < 0:
            raise ValueError("coefficient must be nonnegative")
        if self.coefficient == 0:
            object.__setattr__(self, "sign", 0)
            object.__setattr__(self, "exponent", 0)
        else:
            object.__setattr__(self, "sign", 1 if self.sign > 0 else -1)
            # Remove trailing decimal zeroes from the coefficient.
            c, e = self.coefficient, self.exponent
            while c % 10 == 0:
                c //= 10
                e += 1
            object.__setattr__(self, "coefficient", c)
            object.__setattr__(self, "exponent", e)

    @classmethod
    def parse(cls, text):
        text = text.strip().lower()
        text = text.replace("'","")
        text = text.replace(" ","")
        match = re.fullmatch(
            r"([+-]?)(\d*)(?:\.(\d*))?(?:e([+-]?\d+))?",
            text
        )
        if not match:
            raise ValueError(f"Invalid decimal: {text!r}")

        sign_text, whole, fraction, exp_text = match.groups()
        fraction = fraction or ""
        whole = whole or ""

        if not whole and not fraction:
            raise ValueError("No digits supplied")

        digits = (whole + fraction).lstrip("0")
        if not digits:
            return cls(0, 0, 0)

        sign = -1 if sign_text == "-" else 1
        exponent = int(exp_text or "0") - len(fraction)
        return cls(sign, int(digits), exponent)

    def __str__(self):
        if self.sign == 0:
            return "0"

        digits = str(self.coefficient)
        point = len(digits) + self.exponent

        if -6 <= point <= 21:
            if point <= 0:
                body = "0." + "0" * (-point) + digits
            elif point >= len(digits):
                body = digits + "0" * (point - len(digits))
            else:
                body = digits[:point] + "." + digits[point:]
        else:
            body = digits[0]
            if len(digits) > 1:
                body += "." + digits[1:]
            body += f"e{self.exponent + len(digits) - 1}"

        return ("-" if self.sign < 0 else "") + body

    def _signed_coefficient(self):
        return self.sign * self.coefficient

    def __add__(self, other):
        if not isinstance(other, BigDecimal):
            other = BigDecimal.parse(str(other))

        exponent = min(self.exponent, other.exponent)
        a = self._signed_coefficient() * 10 ** (
            self.exponent - exponent
        )
        b = other._signed_coefficient() * 10 ** (
            other.exponent - exponent
        )
        total = a + b

        return BigDecimal(
            0 if total == 0 else (1 if total > 0 else -1),
            abs(total),
            exponent
        )

    def __sub__(self, other):
        if not isinstance(other, BigDecimal):
            other = BigDecimal.parse(str(other))
        return self + BigDecimal(
            -other.sign, other.coefficient, other.exponent
        )

    def __mul__(
        self,
        other,
        precision=context.DEFAULT_PRECISION,
        rounding=context.DEFAULT_ROUNDING,
    ):
        if not isinstance(other, BigDecimal):
            other = BigDecimal.parse(str(other))

        sign = self.sign * other.sign
        temp = BigDecimal(
            sign,
            self.coefficient * other.coefficient,
            self.exponent + other.exponent
        )
        return temp.round_significant(
            precision=precision,
            rounding=rounding,
        )
    
    
    def __truediv__(
        self,
        other,
        precision=context.DEFAULT_PRECISION,
        rounding=context.DEFAULT_ROUNDING,
    ):
        if not isinstance(other, BigDecimal):
            other = BigDecimal.parse(str(other))

        if other.sign == 0:
            raise ZeroDivisionError("Cannot divide by zero")

        if not isinstance(precision, int) or isinstance(precision, bool):
            raise TypeError("Precision must be an integer")

        if precision < 1:
            raise ValueError("Precision must be at least 1")

        if rounding not in SUPPORTED_ROUNDING:
            raise ValueError(f"Unsupported rounding mode: {rounding}")

        if self.sign == 0:
            return BigDecimal(0, 0, 0)

        numerator = self.coefficient
        denominator = other.coefficient
        exponent_difference = self.exponent - other.exponent

        # Find floor(log10(numerator / denominator)).
        digit_difference = len(str(numerator)) - len(str(denominator))

        if digit_difference >= 0:
            if numerator < denominator * 10**digit_difference:
                digit_difference -= 1
        elif numerator * 10**(-digit_difference) < denominator:
            digit_difference -= 1

        quotient_exponent = exponent_difference + digit_difference
        shift = precision - 1 - digit_difference

        if shift >= 0:
            scaled_numerator = numerator * 10**shift
            scaled_denominator = denominator
        else:
            scaled_numerator = numerator
            scaled_denominator = denominator * 10**(-shift)

        quotient, remainder = divmod(
            scaled_numerator, scaled_denominator
        )

        # Determine rounding using the magnitude of the remainder.
        twice_remainder = 2 * remainder
        comparison = (
            1 if twice_remainder > scaled_denominator
            else -1 if twice_remainder < scaled_denominator
            else 0
        )

        is_exact = remainder == 0
        result_sign = self.sign * other.sign
        increment = False

        if not is_exact:
            if rounding == "up":
                increment = True
            elif rounding == "down":
                increment = False
            elif rounding == "ceiling":
                increment = result_sign > 0
            elif rounding == "floor":
                increment = result_sign < 0
            elif rounding == "half_up":
                increment = comparison >= 0
            elif rounding == "half_down":
                increment = comparison > 0
            elif rounding == "half_even":
                increment = (
                    comparison > 0
                    or (comparison == 0 and quotient % 2 == 1)
                )

        if increment:
            quotient += 1

        return BigDecimal(
            result_sign,
            quotient,
            quotient_exponent - (precision - 1),
        )

    def __pow__(self, exponent, precision=context.DEFAULT_PRECISION):
        if not isinstance(exponent, int) or isinstance(exponent, bool):
            raise TypeError("Exponent must be an integer.")
        if exponent < 0:
            raise ValueError("Negative exponents are not supported here.")

        result = BigDecimal.parse("1")
        base = self
        n = exponent

        while n:
            if n & 1:
                result = result * base
            n >>= 1
            if n:
                base = base * base

        return result.round_significant(precision)

    def round_significant(
        self,
        precision=None,
        rounding=None,
        *,
        contxt=None,
    ):
        if contxt is not None:
            if precision is not None or rounding is not None:
                raise ValueError(
                    "Pass either context or explicit settings, not both"
                )
            precision = contxt.precision
            rounding = contxt.rounding

        if precision is None:
            precision = context.DEFAULT_PRECISION

        if rounding is None:
            rounding = context.DEFAULT_ROUNDING

        if not isinstance(precision, int) or isinstance(precision, bool):
            raise TypeError("Precision must be an integer")

        if precision < 1:
            raise ValueError("Precision must be at least 1")

        if rounding not in SUPPORTED_ROUNDING:
            raise ValueError(f"Unsupported rounding mode: {rounding}")

        if self.sign == 0:
            return self

        digits = len(str(self.coefficient))

        # Number of coefficient digits to discard.
        discarded = digits - precision

        # Already has few enough digits.
        if discarded <= 0:
            return self

        divisor = 10 ** discarded
        quotient, remainder = divmod(self.coefficient, divisor)

        if remainder == 0:
            increment = False
        else:
            twice_remainder = 2 * remainder
            comparison = (
                1 if twice_remainder > divisor
                else -1 if twice_remainder < divisor
                else 0
            )

            increment = False

            if rounding == "up":
                increment = True
            elif rounding == "down":
                increment = False
            elif rounding == "ceiling":
                increment = self.sign > 0
            elif rounding == "floor":
                increment = self.sign < 0
            elif rounding == "half_up":
                increment = comparison >= 0
            elif rounding == "half_down":
                increment = comparison > 0
            elif rounding == "half_even":
                increment = (
                    comparison > 0
                    or (comparison == 0 and quotient % 2 == 1)
                )

        if increment:
            quotient += 1

        return BigDecimal(
            self.sign,
            quotient,
            self.exponent + discarded,
        )

    def log10(value, precision=context.DEFAULT_PRECISION):
        """Approximate log10(BigDecimal) and return a BigDecimal."""
        if not isinstance(value, BigDecimal):
            value = BigDecimal.parse(str(value))

        if value.sign <= 0:
            raise ValueError("log10 requires a positive BigDecimal.")

        coefficient_text = str(value.coefficient).lstrip("0")
        if not coefficient_text:
            raise ValueError("log10(0) is undefined.")

        digits = coefficient_text[:precision]
        leading = int(digits)

        # Normalize leading digits to [1, 10).
        mantissa = leading / (10 ** (len(digits) - 1))
        coefficient_log = (
            len(coefficient_text) - 1 + Decimal(str(mantissa)).log10()
        )

        # Convert the approximation into BigDecimal and add the exponent.
        result = BigDecimal.parse(str(coefficient_log))
        return result + BigDecimal.parse(str(value.exponent))

    def log10pow(value, precision=context.DEFAULT_PRECISION):
            """Another way to approximate log10(BigDecimal) using standard int powers, apparently what HPC uses."""
            if not isinstance(value, BigDecimal):
                value = BigDecimal.parse(str(value))
    
            if value.sign <= 0:
                raise ValueError("log10 requires a positive BigDecimal.")
    
            coefficient_text = str(value.coefficient).lstrip("0")
            if not coefficient_text:
                raise ValueError("log10(0) is undefined.")
    
            orig = f"{Decimal(str(value)):e}"
            working = re.match(r"(\d\.\d+)e\+(\d+)",orig)
            if working is None:
                working = re.match(r"(\d)e\+(\d+)",orig)
                if working is None:
                    working = re.match(r"(\d\.\d+)e(-\d+)",orig)
                    if working is None:
                        working = re.match(r"(\d)e(-\d+)",orig)
            c = Decimal(working.group(1))
            result = str(working.group(2))+"."
            #print("starting with a "+str(working.group(2))+", next is a "+str(c))
            for _ in range(precision):
                orig = f"{(c ** Decimal(10)):e}"
                working = re.match(r"(\d\.\d+)e\+(\d)",orig)
                if working is None:
                    working = re.match(r"(\d)e\+(\d)",orig)
                c = Decimal(working.group(1))
                result += str(working.group(2))
                #print("added a "+str(working.group(2))+", next is a "+str(c))
            return BigDecimal.parse(result)

    def compare(self, other):
        self = BigDecimal.parse(str(self))
        other = BigDecimal.parse(str(other))
        if self.coefficient == other.coefficient and self.exponent == other.exponent:
            return 0
        if self.exponent > other.exponent:
            c = self.coefficient
            c2 = other.coefficient
            for _ in range(self.exponent - other.exponent):
                c *= 10
        else:
            c = other.coefficient
            c2 = self.coefficient
            for _ in range(other.exponent - self.exponent):
                c *= 10
        if c > c2:
            return -1
        else:
            return 1
            
    def __lt__(self, other):
        return self.compare(other) < 0
        
    def __le__(self, other):
        return self.compare(other) <= 0
        
    def __gt__(self, other):
        return self.compare(other) > 0
    
    def __ge__(self, other):
        return self.compare(other) >= 0
        
    def __eq__(self, other):
        return self.compare(other) == 0
        
    def __neg__(self):
        return BigDecimal(-self.sign, self.coefficient, self.exponent)
        
    def __abs__(self):
        return BigDecimal(1, self.coefficient, self.exponent)
        
    def __int__(self):
        return BigDecimal.floor(self)
    
    def __float__(self):
        return float(str(self))
        
    def floor_decimal(self):
        """Floor while preserving the BigDecimal representation."""
        if self.sign == 0:
            return BigDecimal.parse("0")

        if self.exponent >= 0:
            return self

        divisor = 10 ** (-self.exponent)
        quotient, remainder = divmod(
            self.coefficient, divisor
        )

        if self.sign < 0 and remainder:
            quotient += 1

        return BigDecimal(
            self.sign,
            quotient,
            0
        )

    def floor(self):
        """Python-compatible floor returning an int."""
        return int(str(self.floor_decimal()))
            
    def ceil(self):
        if self.exponent<0:
            return BigDecimal.parse("1")
        result = ""
        for i in range(self.exponent+1):
            if i > len(str(self.coefficient))-1:
                result += "0"
            else:
                result += str(self.coefficient)[i]
        if self.sign == -1:
            result = "-"+result
        return BigDecimal.parse(result)+1

    def sqrt(self, precision=None, rounding=None, *, contxt=None):
        """Return the nonnegative square root as a rounded BigDecimal."""
    
        if contxt is not None:
            if precision is not None or rounding is not None:
                raise ValueError(
                    "Pass either context or explicit settings, not both"
                )
            precision = context.DEFAULT_PRECISION
            rounding = context.DEFAULT_ROUNDING
    
        if self.sign < 0:
            raise ValueError("Square root of a negative BigDecimal")
    
        if self.sign == 0 or self.coefficient == 0:
            return BigDecimal(0, 0, 0)
    
        if precision is None:
            precision = context.DEFAULT_PRECISION
    
        if not isinstance(precision, int) or isinstance(precision, bool):
            raise TypeError("Precision must be an integer")
    
        if precision < 1:
            raise ValueError("Precision must be at least 1")
    
        if rounding is None:
            rounding = context.DEFAULT_ROUNDING
    
        if rounding not in SUPPORTED_ROUNDING:
            raise ValueError(f"Unsupported rounding mode: {rounding}")
    
        coefficient = self.coefficient
        exponent = self.exponent
    
        # Make the exponent even so its square root is integral.
        if exponent % 2:
            coefficient *= 10
            exponent -= 1
    
        # Calculate extra digits to reduce truncation error before rounding.
        digits = len(str(coefficient))
        root_digits = (digits + 1) // 2
        extra_digits = max(0, precision - root_digits) + 4
    
        scale = 10 ** (2 * extra_digits)
        root = math.isqrt(coefficient * scale)
    
        result = BigDecimal(
            1,
            root,
            exponent // 2 - extra_digits,
        )
        return result.round_significant(
            precision=precision,
            rounding=rounding,
        )

    def __pow__(self,other,precision=None):
        if precision is None:
            precision = context.DEFAULT_PRECISION
        result = other * self.log10pow(precision)
        resulte = BigDecimal.floor(result)
        resultm = BigDecimal.parse("1")
        remainder = result - resulte
        q = BigDecimal.sqrt(BigDecimal.parse("10"))
        for _ in range(precision):
            remainder *= 2
            if remainder >= BigDecimal.parse("1"):
                resultm *= q
                remainder -= 1
            q = BigDecimal.sqrt(q)
        resultm = BigDecimal.parse(str(resultm))
        if resulte < BigDecimal.parse("4000"):
            if resulte < 0:
                result = resultm * BigDecimal.parse("0."+("0"*-int((resulte+1)))+"1")
            else:
                result = resultm * BigDecimal.parse("1"+("0"*int(resulte)))
            return result.round_significant(
                precision=precision,
            )
        else:
            return SciNot(resultm,resulte)