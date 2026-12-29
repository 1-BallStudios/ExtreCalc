from arithmetic import *
from biginteger import BigInt
from bigdecimal import BigDecimal
from scinot import SciNot
from expantanum import ExpantaNum
import power_normalizer
import ast
import io
import tokenize
import re
import os
import sys
import math
import operator
from http.server import BaseHTTPRequestHandler, HTTPServer
import urllib.parse
import webbrowser
import time

sys.set_int_max_str_digits(0)
super = ["⁰","¹","²","³","⁴","⁵","⁶","⁷","⁸","⁹"]
nones = ["","thousand","million","billion","trillion","quadrillion","quintillion","sextillion","septillion","octillion","nonillion"]
ones = ["","un","duo","tre","quadra","quin","sexa","septen","octo","novem"]
tens = ["","deci","viginti","triginti","quadraginti","quinquadraginti","sexaginti","septaginti","octoginti","nonaginti"]
hundreds = ["","centi","ducenti","trucenti","quadragenti","quingenti","sexscenti","septingenti","octingenti","nongenti"]
group_pre = ["null","","du","tri","quadri","quin","sex","septi","octom","noni"]
group_post = ["","milli","micri","nani","pici","femti","atti","out of bounds"]
superBool = True
separator = True

def parse_number(text):
    """Parse a numeric literal without converting it to float."""
    text = text.strip()

    # Scientific notation: 1.23e100
    if "e" in text.lower():
        return SciNot.parse(text)

    # Decimal notation: 1.23
    if "." in text:
        return BigDecimal.parse(text)

    # Integer notation: 123
    return BigInt(int(text))

CURRENT_EXPRESSION = ""

def tokenize_input(text):
    # Convert Power Tower literals before Python tokenizes the expression.
    text = re.sub(
        r'(?<![A-Za-z0-9_.])(\d+)PT(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)',
        lambda m: f"PowerTower.parse('{m.group(1)}PT{m.group(2)}')",
        text,
        flags=re.IGNORECASE,
    )

    tokens = []

    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type in (
            tokenize.NUMBER,
            tokenize.OP,
            tokenize.NAME,
            tokenize.STRING,
        ):
            tokens.append(tok.string)

    return tokens

# Allowed arithmetic operations.
BINARY_OPERATORS = {
    ast.Add: add,
    ast.Sub: subtract,
    ast.Mult: multiply,
    ast.Div: divide,
    ast.FloorDiv: integer_divide,
    ast.Mod: remainder,
    ast.Pow: power,
    ast.LShift: expansion,
    ast.RShift: factorial,
}

UNARY_OPERATORS = {
    ast.UAdd: operator.pos,
    ast.USub: negate,
}

FUNCTIONS = {
    "sqrt": sqrt,
    "log": log10,
    "logb": logb,
    "ackermann": ackermann_dispatch,
}

TERNARY_OPERATORS = {
    "@": {
        "name": "arrow",
        "function": arrow,
    },
}

VARIABLES = {
    "ans": "",
    "pi": "3.141592653589793",
    "e": "2.718281828459045",
}

def get_power_chain(node):
    """Extract a right-associative exponent chain from an AST node."""
    if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Pow):
        return None

    bases = []
    current = node

    while isinstance(current, ast.BinOp) and isinstance(current.op, ast.Pow):
        bases.append(current.left)
        current = current.right

    bases.append(current)
    return bases


def get_integer_literal(node):
    """Return an integer literal, or None if the node isn't one."""
    if not isinstance(node, ast.Constant):
        return None

    value = node.value
    if isinstance(value, int) and not isinstance(value, bool):
        return value

    return None

def evaluate_node(node):
    def get_power_chain(node):
        """Extract the bases of a right-associated power chain."""
        if not (
            isinstance(node, ast.BinOp)
            and isinstance(node.op, ast.Pow)
        ):
            return None

        bases = []
        current = node

        while isinstance(current, ast.BinOp) and isinstance(
            current.op, ast.Pow
        ):
            bases.append(current.left)
            current = current.right

        bases.append(current)
        return bases
    if isinstance(node, ast.Expression):
        return evaluate_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return "Boolean constants are not allowed."

        if isinstance(node.value, (int, float)):
            literal = ast.get_source_segment(CURRENT_EXPRESSION, node)
            if literal is None:
                return "Could not read numeric literal."

            return parse_number(literal)
        return "Only numeric constants are allowed."
    
    if (
        isinstance(node, ast.BinOp)
        and isinstance(node.op, ast.MatMult)
        and isinstance(node.left, ast.BinOp)
        and isinstance(node.left.op, ast.MatMult)
    ):
        # Recognize the left-associated AST for: a @ c @ b
        a_node = node.left.left
        c_node = node.left.right
        b_node = node.right

        a = evaluate_node(a_node)
        c = evaluate_node(c_node)
        b = evaluate_node(b_node)

        for value in (a, c, b):
            if isinstance(value, str):
                return value

        try:
            return TERNARY_OPERATORS["@"]["function"](a, c, b)
        except (
            ArithmeticError,
            TypeError,
            ValueError,
            NotImplementedError,
        ) as exc:
            return f"{exc}"

    if isinstance(node, ast.BinOp):
        op_type = type(node.op)
    
        if op_type not in BINARY_OPERATORS:
            return f"Unsupported operator: {op_type.__name__}"

        if isinstance(node.op, ast.Pow):
            chain = get_power_chain(node)

            if chain is not None and len(chain) >= 3:
                integer_bases = [
                    get_integer_literal(part)
                    for part in chain
                ]

                if all(value is not None for value in integer_bases):
                    try:
                        return power_normalizer.normalize_powertower(
                            power_normalizer.normalize_power_chain(integer_bases)
                        )    
                    except (
                        ArithmeticError,
                        TypeError,
                        ValueError,
                        NotImplementedError,
                    ) as exc:
                        return f"{exc}"

        left = evaluate_node(node.left)
        right = evaluate_node(node.right)

        # Don't try to perform arithmetic on an existing error message.
        if isinstance(left, str) and "" in left:
            return left
        if isinstance(right, str) and "" in right:
            return right

        try:
            return BINARY_OPERATORS[op_type](left, right)
        except (ArithmeticError, TypeError, ValueError, NotImplementedError) as exc:
            return f"{exc}"

    if isinstance(node, ast.UnaryOp):
        op_type = type(node.op)

        if op_type not in UNARY_OPERATORS:
            return f"Unsupported unary operator: {op_type.__name__}"

        operand = evaluate_node(node.operand)

        if isinstance(operand, str) and "" in operand:
            return operand

        try:
            return UNARY_OPERATORS[op_type](operand)
        except (ArithmeticError, TypeError, ValueError, NotImplementedError) as exc:
            return f"{exc}"

    if isinstance(node, ast.Call):
        if (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "PowerTower"
            and node.func.attr == "parse"
            and len(node.args) == 1
            and not node.keywords
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            return PowerTower.parse(node.args[0].value)

           # Ordinary registered functions, e.g. sqrt(25), log(1000)
        if isinstance(node.func, ast.Name):
            name = node.func.id


            if name not in FUNCTIONS:
                return f"Unknown function: {name}"


            if node.keywords:
                return "Keyword arguments are not supported."


            args = [evaluate_node(arg) for arg in node.args]

            for arg in args:
                if isinstance(arg, str) and "" in arg:
                    return arg

            try:
                return FUNCTIONS[name](*args)
            except (
                ArithmeticError,
                TypeError,
                ValueError,
                NotImplementedError,
            ) as exc:
                return f"{exc}"


        return "Unsupported function call."


    if isinstance(node, ast.Name):
        if node.id in VARIABLES:
            value = VARIABLES[node.id]

            if isinstance(value, str):
                return parse_number(value)

            return value

        return f"Unknown variable: {node.id}"
    
    return f"Unsupported expression: {type(node).__name__}"

def normalize_operators(text):
    result = []
    depth = 0
    powerCount = 0
    c = 0
    while c < len(text):
        if text[c] == "{" and text[c+1] == "{" and text[c+2] == "1" and text[c+3] == "}" and text[c+4] == "}":
            result.append(" << ")
            c += 4
        elif text[c] == "!":
            result.append(" >> ")
            result.append("0")
        elif text[c] == "{":
            depth += 1
            result.append(" @ ")
        elif text[c] == "}":
            if depth == 0:
                raise SyntaxError("Unmatched closing brace.")
            depth -= 1
            result.append(" @ ")
        elif text[c] == "^":
            if text[c+1] == "^":
                powerCount += 1
            elif powerCount != 0:
                result.append(" @ "+str(powerCount+1)+" @ ")
                powerCount = 0
            else:
                result.append(" ** ")
        else:
            result.append(text[c])
        c += 1

    if depth != 0:
        raise SyntaxError("Unmatched opening brace.")

    return "".join(result)

def evaluate_tokens(tokens):
    global CURRENT_EXPRESSION
    expression = "".join(tokens)
    CURRENT_EXPRESSION = normalize_operators(expression)

    tree = ast.parse(CURRENT_EXPRESSION, mode="eval")
    return evaluate_node(tree)

def add_separators(string):
    a = f"{Decimal(string):,}".replace(",","'")
    if not "." in string:
        return a
    s = ""
    for c in range(a.index(".")):
        s += a[c]
    a = s
    for c in range(string.index("."),len(string)):
        if (c-string.index(".")) % 3 == 0 and c != string.index("."):
            a+=string[c]+" "
        else:
            a+=string[c]
    return a

def to_illion(number):
    coe = add_separators(str(number.coefficient * (10**(number.exponent%3)))) + " "
    illion = int((number.exponent-3)/3)
    groups = []
    pot = ""
    if illion < 10:
    	return coe + nones[illion+1] + "llion"
    s = str(illion)
    display = ""
    for i in range(len(s)):
    	digit = int(s[i])
    	pos = len(s) - 1 - i
    	level = int(pos / 3)
    	if digit == 0: continue
    	if pos % 3 == 2:
    		pot += hundreds[digit]
    	elif pos % 3 == 1:
    		pot = tens[digit] + pot
    	else:
    		if pos == 0:
    			pot = ones[digit] + pot
    		else:
    			pot = group_pre[digit] + pot
    	if pos % 3 == 0 and pos > 0:
    		pot += group_post[level]
    		groups.append(pot)
    		pot = ""
    groups.append(pot)
    for j in range(len(groups)-1,-1,-1):
    	display += groups[j]
    return coe + display + "llion"

def process_input(INPUT):
    timeStart = time.perf_counter_ns()
    try:
        if isinstance(evaluate_tokens(tokenize_input(INPUT)), BigDecimal) or (isinstance(evaluate_tokens(tokenize_input(INPUT)), SciNot) and evaluate_tokens(tokenize_input(INPUT)).exponent < context.MAX_BIGINT_SCINOT_CONVERSION_DIGITS):
            VARIABLES["ans"] = str(BigDecimal.round_significant(BigDecimal.parse(str(evaluate_tokens(tokenize_input(INPUT)))),precision = 31))
        elif isinstance(evaluate_tokens(tokenize_input(INPUT)), ExpantaNum):
            VARIABLES["ans"] = ExpantaNum.to_str(evaluate_tokens(tokenize_input(INPUT)),superBool)
        else:
            VARIABLES["ans"] = str(evaluate_tokens(tokenize_input(INPUT)))
        if superBool == True and VARIABLES["ans"].__contains__("e") and not VARIABLES["ans"].__contains__("PT"):
            exponent = str(SciNot.parse(VARIABLES["ans"]).exponent)
            for i in range(10):
                exponent = exponent.replace(str(i),super[i])
            if separator == True:
                return [add_separators(str(SciNot.parse(VARIABLES["ans"]).coefficient))+" × 10"+exponent,"took " + str((time.perf_counter_ns()-timeStart)/1000000000) + " seconds", to_illion(evaluate_tokens(tokenize_input(INPUT)))]
            else:
                return [str(SciNot.parse(VARIABLES["ans"]).coefficient)+" × 10"+exponent,"took " + str((time.perf_counter_ns()-timeStart)/1000000000) + " seconds", to_illion(evaluate_tokens(tokenize_input(INPUT)))]
        elif separator == True and not VARIABLES["ans"].__contains__("e") and not VARIABLES["ans"].__contains__("PT") and not VARIABLES["ans"].__contains__("^") and not VARIABLES["ans"].__contains__("{"):
            return [add_separators(VARIABLES["ans"]),"took " + str((time.perf_counter_ns()-timeStart)/1000000000) + " seconds"]
        else:
            return [VARIABLES["ans"],"took " + str((time.perf_counter_ns()-timeStart)/1000000000) + " seconds"]
    except:
        return ["Invalid Syntax"]

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/process"):
            query = urllib.parse.urlparse(self.path).query
            params = urllib.parse.parse_qs(query)
            user_value = params.get("value", [""])[0]

            results = process_input(user_value)

            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()

            for item in results:
                block = f"<p>{item}</p>"
                self.wfile.write(block.encode("utf-8"))
            return

        html = """
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>ExtreCalc</title>
            <style> body { font-family: Helvetica; weight: Bold } </style>
        </head>
        <body>
            <h3>Go ahead -- just TRY to make me overflow!</h3>
            <h1>ExtreCalc</h1>
            <h2>v. -0.0</h2>
            <p>Made by Robert Kim (1-Ball) with the help of many others</p>

            <input id="userInput" placeholder="27^(86!)">
            <button onclick="sendToPython()">Calculate!</button>

            <p><span id="result"></span></p>

            <script>
                let sound;

                window.addEventListener("load", () => {
                    sound = new Audio("ExtreCalc/fears-to-fathom-notification.mp3");
                });

                function sendToPython() {
                    sound.play().then(() => {
                        sound.pause();
                        sound.currentTime = 0;
                    }).catch(() => {});

                    fetch("/process?value=" + encodeURIComponent(
                        document.getElementById("userInput").value
                    ))
                    .then(r => r.text())
                    .then(text => {
                        sound.currentTime = 0;
                        sound.play().catch(err => console.log(err));
                        document.getElementById("result").innerHTML = text;
                    });
                }
            </script>

            <table border="1" style="border-collapse: collapse;">
            <caption>Below is a list of all functions and operations:</caption>
            <tbody>
            <tr><td>a + b</td>
            <td>addition</td></tr>
            <tr><td>a - b</td>
            <td>subtraction</td></tr>
            <tr><td>a * b</td>
            <td>multiplication</td></tr>
            <tr><td>a / b</td>
            <td>division</td></tr>
            <tr><td>a ^ b</td>
            <td>exponentiation</td></tr>
            <tr><td>a // b</td>
            <td>integer division</td></tr>
            <tr><td>a % b</td>
            <td>remainder</td></tr>
            <tr><td>sqrt(a)</td>
            <td>square root</td></tr>
            <tr><td>log(a)</td>
            <td>base-10 logarithm</td></tr>
            <tr><td>logb(a,b)</td>
            <td>base-b logarithm</td></tr>
            <tr><td>a!</td>
            <td>factorial</td></tr>
            <tr><td>a{c}b</td>
            <td>hyperoperation</td></tr>
            <tr><td>ackermann(a)</td>
            <td>ath ackermann number</td></tr>
            <tr><td>ackermann(a,b)</td>
            <td>A(a,b)</td></tr>
            </tbody>
            </table>
            <p>----- CREDITS -----</p>
            <p>Made By Robert Kim (1-Ball)</p>
            <p>with some help from:</p>
            <p>ChatGPT</p>
            <p>ExpantaNum.js</p>
            <p>NCalc Fx</p>
            <p>Omega Calculator</p>
            <p>HyperCalc JavaScript</p>
            <p>PenguinMod</p>
            <p>The Googology Wiki</p>
            <p>mrob.com</p>
            <p>and of course, all of you. :)</p>
        </body>
        </html>
        """

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(html.encode())

server = HTTPServer(("localhost", 8000), Handler)
webbrowser.open("http://localhost:8000")
server.serve_forever()