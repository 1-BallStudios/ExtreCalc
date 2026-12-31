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
import traceback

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
    evaluated = evaluate_tokens(tokenize_input(INPUT))
    try:
        if isinstance(evaluated, str):
            if evaluated == "('unexpected EOF in multi-line statement', (1, 0))":
                return ["Unmatched opening brace."],True
            else:
                return [evaluated],True
        if isinstance(evaluated, BigDecimal) or (isinstance(evaluated, SciNot) and evaluated.exponent < context.MAX_BIGINT_SCINOT_CONVERSION_DIGITS):
            VARIABLES["ans"] = str(BigDecimal.round_significant(BigDecimal.parse(str(evaluated)),precision = 31))
        elif isinstance(evaluated, ExpantaNum):
            VARIABLES["ans"] = ExpantaNum.to_str(evaluated,superBool)
        else:
            VARIABLES["ans"] = str(evaluated)
        if superBool == True and VARIABLES["ans"].__contains__("e") and not VARIABLES["ans"].__contains__("PT"):
            exponent = str(SciNot.parse(VARIABLES["ans"]).exponent)
            for i in range(10):
                exponent = exponent.replace(str(i),super[i])
            if separator == True:
                return [add_separators(str(SciNot.parse(VARIABLES["ans"]).coefficient))+" × 10"+exponent,"took " + str((time.perf_counter_ns()-timeStart)/1000000000) + " seconds", to_illion(evaluated)],False
            else:
                return [str(SciNot.parse(VARIABLES["ans"]).coefficient)+" × 10"+exponent,"took " + str((time.perf_counter_ns()-timeStart)/1000000000) + " seconds", to_illion(evaluated)],False
        elif separator == True and not VARIABLES["ans"].__contains__("e") and not VARIABLES["ans"].__contains__("PT") and not VARIABLES["ans"].__contains__("^") and not VARIABLES["ans"].__contains__("{"):
            return [add_separators(VARIABLES["ans"]),"took " + str((time.perf_counter_ns()-timeStart)/1000000000) + " seconds"],False
        else:
            return [VARIABLES["ans"],"took " + str((time.perf_counter_ns()-timeStart)/1000000000) + " seconds"],False
    except (ArithmeticError, TypeError, ValueError, NotImplementedError, OverflowError, ZeroDivisionError, RuntimeError, SyntaxError, tokenize.TokenError) as exc:
            if f"{exc}" == "('unexpected EOF in multi-line statement', (1, 0))":
                return ["Unmatched opening brace."],True
            else:
                return [f"{exc}"],True
    return ["Invalid Syntax"],True

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/process"):
            query = urllib.parse.urlparse(self.path).query
            params = urllib.parse.parse_qs(query)
            user_value = params.get("value", [""])[0]

            is_error = False

            try:
                results, is_error = process_input(user_value)

                # A string returned directly is treated as an error.
                if isinstance(results, str):
                    is_error = True
                    results = [results]

            except (
                ArithmeticError,
                TypeError,
                ValueError,
                NotImplementedError,
                OverflowError,
                ZeroDivisionError,
                RuntimeError,
                SyntaxError,
                tokenize.TokenError
            ) as e:
                results = [str(e)]
                is_error = True

            self.send_response(200)
            self.send_header("X-ExtreCalc-Error", "1" if is_error else "0")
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
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>ExtreCalc</title>

            <style>
                :root {
                    color-scheme: dark;
                    --background: #080d18;
                    --panel: #111b2d;
                    --panel-light: #192840;
                    --cyan: #55dfff;
                    --blue: #328bff;
                    --gold: #ffc857;
                    --text: #e8f0fa;
                    --muted: #91a2ba;
                    --border: #263a55;
                }

                * {
                    box-sizing: border-box;
                }

                body {
                    margin: 0;
                    padding: 30px 20px;
                    background:
                        radial-gradient(ellipse at top, #172a46 0%, transparent 60%),
                        var(--background);
                    color: var(--text);
                    font-family: Helvetica, Arial, sans-serif;
                }

                .container {
                    max-width: 1050px;
                    margin: auto;
                }

                header {
                    text-align: center;
                    padding: 35px 15px 25px;
                }

                .tagline {
                    color: var(--gold);
                    font-size: 14px;
                    letter-spacing: 2px;
                    text-transform: uppercase;
                }

                h1 {
                    color: var(--cyan);
                    font-size: clamp(42px, 8vw, 68px);
                    margin: 12px 0 0;
                    letter-spacing: 3px;
                    text-shadow: 0 0 25px #168dff55;
                }

                .version {
                    color: var(--muted);
                    font-size: 15px;
                    margin-top: 5px;
                }

                .credits-intro {
                    color: var(--muted);
                    font-size: 14px;
                    margin-top: 18px;
                }

                .calculator {
                    background: var(--panel);
                    border: 1px solid var(--border);
                    border-radius: 14px;
                    padding: 25px;
                    box-shadow: 0 12px 45px #0005;
                }

                .section-label {
                    color: var(--cyan);
                    font-size: 12px;
                    font-weight: bold;
                    letter-spacing: 2px;
                    text-transform: uppercase;
                    margin-bottom: 12px;
                }

                .input-area {
                    display: flex;
                    gap: 10px;
                }

                input {
                    flex: 1;
                    min-width: 0;
                    padding: 15px;
                    background: #080f1d;
                    border: 1px solid #34516f;
                    border-radius: 8px;
                    color: white;
                    font-size: 17px;
                    outline: none;
                }

                input:focus {
                    border-color: var(--cyan);
                    box-shadow: 0 0 12px #55dfff33;
                }

                button {
                    padding: 0 25px;
                    border: none;
                    border-radius: 8px;
                    background: var(--blue);
                    color: white;
                    font-size: 15px;
                    font-weight: bold;
                    cursor: pointer;
                    transition: 0.2s;
                }

                button:hover {
                    background: #55a5ff;
                    box-shadow: 0 0 18px #328bff66;
                }

                .result-panel {
                    margin-top: 22px;
                    padding: 20px;
                    min-height: 100px;
                    background: #080f1d;
                    border: 1px solid var(--border);
                    border-left: 4px solid var(--gold);
                    border-radius: 8px;
                    overflow-wrap: anywhere;
                }

                .result-label {
                    color: var(--gold);
                    font-size: 12px;
                    font-weight: bold;
                    letter-spacing: 2px;
                    margin-bottom: 12px;
                }

                #result {
                    font-family: Consolas, monospace;
                    font-size: 16px;
                    line-height: 1.7;
                }

                /* Error appearance */
                .result-panel.error {
                    background: #190d17;
                    border-color: #71313e;
                    border-left-color: #ff4d61;
                }

                .result-panel.error .result-label {
                    color: #ff5368;
                }

                .result-panel.error #result {
                    color: #ffc2cb;
                }

                .reference {
                    margin-top: 30px;
                    background: var(--panel);
                    border: 1px solid var(--border);
                    border-radius: 12px;
                    padding: 22px;
                }

                h2 {
                    color: var(--cyan);
                    margin-top: 0;
                }

                table {
                    width: 100%;
                    border-collapse: collapse;
                    margin-top: 15px;
                }

                th, td {
                    padding: 10px 12px;
                    text-align: left;
                    border-bottom: 1px solid var(--border);
                }

                th {
                    color: var(--cyan);
                    background: var(--panel-light);
                }

                td:first-child {
                    color: var(--gold);
                    font-family: Consolas, monospace;
                    white-space: nowrap;
                }

                tr:last-child td {
                    border-bottom: none;
                }

                .credits {
                    margin-top: 30px;
                    padding: 22px;
                    text-align: center;
                    color: var(--muted);
                    background: #0c1422;
                    border-radius: 12px;
                    border: 1px solid var(--border);
                    line-height: 1.8;
                }

                .credits strong {
                    color: var(--cyan);
                    letter-spacing: 2px;
                }

                footer {
                    text-align: center;
                    color: #64758d;
                    font-size: 12px;
                    margin-top: 25px;
                }

                @media (max-width: 600px) {
                    body {
                        padding: 12px;
                    }

                    .calculator {
                        padding: 16px;
                    }

                    .input-area {
                        flex-direction: column;
                    }

                    input, button {
                        min-height: 48px;
                    }

                    button {
                        padding: 12px;
                    }

                    th, td {
                        padding: 8px;
                        font-size: 13px;
                    }
                }
            </style>
        </head>

        <body>
        <div class="container">

            <header>
                <div class="tagline">Go ahead. Just TRY to make me overflow!</div>
                <h1>ExtreCalc</h1>
                <div class="version">Version -0.0</div>
                <p class="credits-intro">
                    Made by Robert Kim (1-Ball) with the help of many others
                </p>
            </header>

            <main>
                <section class="calculator">
                    <div class="section-label">Expression input</div>

                    <div class="input-area">
                        <input
                            id="userInput"
                            placeholder="27^(86!)"
                            autocomplete="off"
                        >
                        <button onclick="sendToPython()">Calculate!</button>
                    </div>

                    <div class="result-panel" id="resultPanel">
                        <div class="result-label" id="resultLabel">RESULT</div>
                        <span id="result"></span>
                    </div>
                </section>

                <section class="reference">
                    <h2>Function Reference</h2>
                    <p style="color: var(--muted)">
                        Below is a list of supported functions and operations.
                    </p>

                    <table>
                        <thead>
                            <tr>
                                <th>Expression</th>
                                <th>Operation</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr><td>a + b</td><td>Addition</td></tr>
                            <tr><td>a - b</td><td>Subtraction</td></tr>
                            <tr><td>a * b</td><td>Multiplication</td></tr>
                            <tr><td>a / b</td><td>Division</td></tr>
                            <tr><td>a ^ b</td><td>Exponentiation</td></tr>
                            <tr><td>a // b</td><td>Integer division</td></tr>
                            <tr><td>a % b</td><td>Remainder</td></tr>
                            <tr><td>sqrt(a)</td><td>Square root</td></tr>
                            <tr><td>log(a)</td><td>Base-10 logarithm</td></tr>
                            <tr><td>logb(a,b)</td><td>Base-b logarithm</td></tr>
                            <tr><td>a!</td><td>Factorial</td></tr>
                            <tr><td>a{c}b</td><td>Hyperoperation</td></tr>
                            <tr><td>ackermann(a)</td><td>Ath Ackermann number</td></tr>
                            <tr><td>ackermann(a,b)</td><td>A(a,b)</td></tr>
                        </tbody>
                    </table>
                </section>

                <section class="credits">
                    <strong>----- CREDITS -----</strong>
                    <p>Made by Robert Kim (1-Ball)</p>
                    <p>With some help from:</p>
                    <p>
                        ChatGPT · ExpantaNum.js · NCalc Fx · Omega Calculator<br>
                        HyperCalc JavaScript · PenguinMod · The Googology Wiki<br>
                        mrob.com
                    </p>
                    <p>And of course, all of you. :)</p>
                </section>
            </main>

            <footer>
                ExtreCalc · Built for numbers that refuse to stay small.
            </footer>

        </div>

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
                .then(response => {
                    const isError = response.headers.get("X-ExtreCalc-Error") === "1";

                    return response.text().then(text => ({
                        text: text,
                        isError: isError
                    }));
                })
                .then(data => {
                    sound.currentTime = 0;
                    sound.play().catch(err => console.log(err));

                    const panel = document.getElementById("resultPanel");
                    const label = document.getElementById("resultLabel");

                    panel.classList.toggle("error", data.isError);
                    label.textContent = data.isError ? "ERROR" : "RESULT";

                    document.getElementById("result").innerHTML = data.text;
                });
            }

            document.getElementById("userInput").addEventListener("keydown", event => {
                if (event.key === "Enter") {
                    sendToPython();
                }
            });
        </script>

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