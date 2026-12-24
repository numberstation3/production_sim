/** Value of a small calculation like "120+35/2" or "-(3,5*2)", null if it is not valid. */
export function calculate(text: string): number | null {
  const tokens = text.replaceAll(",", ".").match(/\d+\.?\d*|\.\d+|[-+*/()]|\S/g) ?? [];
  let at = 0;

  const sum = (): number => {
    let value = product();
    while (tokens[at] === "+" || tokens[at] === "-") {
      value = tokens[at++] === "+" ? value + product() : value - product();
    }
    return value;
  };
  const product = (): number => {
    let value = sign();
    while (tokens[at] === "*" || tokens[at] === "/") {
      value = tokens[at++] === "*" ? value * sign() : value / sign();
    }
    return value;
  };
  const sign = (): number => {
    if (tokens[at] === "-") {
      at++;
      return -sign();
    }
    if (tokens[at] === "+") at++;
    if (tokens[at] === "(") {
      at++;
      const value = sum();
      return tokens[at++] === ")" ? value : Number.NaN;
    }
    const token = tokens[at++];
    return token === undefined ? Number.NaN : Number(token);
  };

  const value = sum();
  return at === tokens.length && Number.isFinite(value) ? value : null;
}
