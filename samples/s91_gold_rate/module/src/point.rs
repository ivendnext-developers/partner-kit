//! S91's check module (`check/1`): at Pay, a line with NO PRICE AT ALL is refused, on the server and on a till that is offline.
//!
//! In: the sale's context (`contracts/pages/partner_check.md`, section 3). Out: `{"verdict":"allow"}`, or a refusal that names
//! the first such line's item code (a module is sent no item name).
//!
//! NO PRICE AT ALL is four marks read together: the rate is 0, nothing was taken off (`discount_minor` 0), it is not a
//! pricing rule's free row (`is_free_item` 0), and no unit of it is a promotion's (`promo_qty_milli` 0). So a rule's free
//! row, a promotion's free article and a cashier's full discount still ring. An item set up at price 0 is refused too.
//!
//! The till takes a sentence of 1 to 140 characters with no `<`, `>`, control, separator, direction or private-use character,
//! and throws the WHOLE answer away otherwise: the code is cleaned and cut here, never sent as it is.

use crate::json::{obj, s, Value};

const LINES_MAX: usize = 500;
const TEXT_MAX: usize = 140;
const TAIL: &str = " has no price. Ask head office for today's price; if the till is offline, connect it.";

/// A mark of a line. One that is missing or is not a whole number is no answer: the retailer's own choice for that applies.
fn mark(line: &Value, key: &str, at: usize) -> Result<i64, String> {
    match line.get(key) {
        Some(Value::Int(n)) => Ok(*n),
        _ => Err(format!("lines[{at}].{key}")),
    }
}

fn shown(c: char) -> bool {
    !(c == '<' || c == '>' || c.is_control()
        || matches!(c, '\u{2028}' | '\u{2029}' | '\u{202a}'..='\u{202e}' | '\u{2066}'..='\u{2069}'
                       | '\u{e000}'..='\u{f8ff}' | '\u{f0000}'..='\u{10ffff}'))
}

fn refusal(code: &str) -> String {
    let clean: String = code.chars().filter(|c| shown(*c)).collect();
    let clean = clean.trim();
    let room = TEXT_MAX - TAIL.chars().count();
    let name: String = if clean.is_empty() {
        "This line".into()
    } else if clean.chars().count() <= room {
        clean.into()
    } else {
        clean.chars().take(room - 1).chain(core::iter::once('…')).collect()
    };
    format!("{name}{TAIL}")
}

pub fn decide(input: &Value) -> Result<Value, String> {
    let lines = match input.get("lines") {
        Some(Value::Arr(a)) if a.len() <= LINES_MAX => a,
        _ => return Err("lines".into()),
    };
    for (i, line) in lines.iter().enumerate() {
        let (rate, off) = (mark(line, "rate_minor", i)?, mark(line, "discount_minor", i)?);
        let (free, promo) = (mark(line, "is_free_item", i)?, mark(line, "promo_qty_milli", i)?);
        if rate == 0 && off == 0 && free == 0 && promo == 0 {
            let code = match line.get("item_code") {
                Some(Value::Str(x)) => x.as_str(),
                _ => return Err(format!("lines[{i}].item_code")),
            };
            return Ok(obj(vec![("verdict", s("refuse")), ("reason", s(&refusal(code)))]));
        }
    }
    Ok(obj(vec![("verdict", s("allow"))]))
}

#[cfg(test)]
mod tests {
    use super::{refusal, TEXT_MAX};

    fn run(x: &str) -> String {
        String::from_utf8(crate::answer(x.as_bytes())).unwrap()
    }

    fn line(code: &str, rate: i64, off: i64, free: i64, promo: i64) -> String {
        format!(r#"{{"line_no":1,"item_code":"{code}","rate_minor":{rate},"discount_minor":{off},"is_free_item":{free},"promo_qty_milli":{promo}}}"#)
    }

    #[test]
    fn only_all_four_marks_at_nothing_is_no_price() {
        for (rate, off, free, promo, refused) in
            [(0, 0, 0, 0, true), (1, 0, 0, 0, false), (0, 1, 0, 0, false), (0, 0, 1, 0, false), (0, 0, 0, 1000, false)]
        {
            let out = run(&format!(r#"{{"lines":[{}]}}"#, line("COIN", rate, off, free, promo)));
            assert_eq!(out.contains("refuse"), refused, "{rate} {off} {free} {promo}: {out}");
        }
    }

    #[test]
    fn a_later_line_is_found_and_named() {
        let out = run(&format!(r#"{{"lines":[{},{}]}}"#, line("TEA", 900, 0, 0, 0), line("BAR-10G", 0, 0, 0, 0)));
        assert_eq!(out, r#"{"verdict":"refuse","reason":"BAR-10G has no price. Ask head office for today's price; if the till is offline, connect it."}"#);
    }

    #[test]
    fn no_line_is_nothing_to_refuse() {
        assert_eq!(run(r#"{"lines":[]}"#), r#"{"verdict":"allow"}"#);
    }

    #[test]
    fn the_sentence_always_fits_the_till() {
        for code in ["", "  ", "<b>", "A<B>\u{202e}C", &"x".repeat(140), &"ذ".repeat(140), &"💍".repeat(140)] {
            let said = refusal(code);
            assert!((1..=TEXT_MAX).contains(&said.chars().count()), "{code}");
            assert!(!said.contains(['<', '>', '\u{202e}']) && said.trim() == said, "{said}");
        }
        assert!(refusal("A<B>\u{202e}C").starts_with("ABC has no price."));
        assert!(refusal("<>").starts_with("This line has no price."));
    }

    #[test]
    fn a_mark_it_cannot_read_is_no_answer() {
        assert_eq!(run(r#"{"v":1}"#), r#"{"error":"invalid_input","at":"lines"}"#);
        assert_eq!(run(r#"{"lines":[{"rate_minor":0}]}"#), r#"{"error":"invalid_input","at":"lines[0].discount_minor"}"#);
    }
}
