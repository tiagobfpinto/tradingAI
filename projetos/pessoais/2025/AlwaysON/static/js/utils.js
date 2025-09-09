export function toggleElementById(id) {
    const el = document.getElementById(id);
    if (el) {
        el.style.display =
            el.style.display === "none" ? "block" : "none";
    }
}

export async function postData(url = "", data = {}) {
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(data)
    });
    return response.json();
}