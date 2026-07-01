import json
import time
import os
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from modules.ai.openaiConnections import ai_completion
from modules.helpers import print_lg
import tkinter as tk
from tkinter import messagebox

def automated_form_fill(driver, form_url: str, applicant_data: dict, ai_client, resume_path: str):
    """
    Navigates to the external form URL, uses AI to semantically map the applicant's data
    to the dynamic form fields, and injects the answers. Pauses for manual review before submit.
    """
    print_lg(f"Navigating to external application form: {form_url}")
    driver.get(form_url)
    
    wait = WebDriverWait(driver, 10)
    try:
        wait.until(EC.presence_of_element_located((By.TAG_NAME, "form")))
    except Exception as e:
        print_lg(f"Could not find a <form> element on the page: {e}")
        return False
        
    js_script = """
    return Array.from(document.querySelectorAll("input, textarea, select")).map(input => {
        let isHidden = input.type === 'hidden';
        let isDropdown = false;
        let labelText = "";
        let options = [];

        if (isHidden) {
            let parentDropdown = input.closest('.ui.dropdown');
            if (parentDropdown) {
                isDropdown = true;
                isHidden = false; 
                let items = parentDropdown.querySelectorAll('.menu .item');
                items.forEach(item => {
                    let val = item.getAttribute('data-value') || item.innerText.trim();
                    if (val) options.push(val);
                });
            } else {
                return null;
            }
        }

        if (input.tagName.toLowerCase() === 'select') {
            isDropdown = true;
            let items = input.querySelectorAll('option');
            items.forEach(item => {
                if(item.value) options.push(item.value);
            });
        }

        if (input.id) {
            let lbl = document.querySelector(`label[for='${input.id}']`);
            if (lbl) labelText = lbl.innerText.trim();
        }
        
        if (!labelText) {
            labelText = input.getAttribute("data-vv-as") || input.placeholder || input.getAttribute("aria-label") || "";
        }
        
        if (isHidden) return null;
        
        return { 
            name: input.name || input.id, 
            type: isDropdown ? "dropdown" : input.type || input.tagName.toLowerCase(), 
            label: labelText, 
            id: input.id,
            options: options.length > 0 ? options : undefined
        };
    }).filter(field => field && field.name);
    """
    
    field_schema = driver.execute_script(js_script)
    print_lg(f"Extracted {len(field_schema)} visible fields for AI mapping.")
    
    applicant_data["resume"] = os.path.abspath(resume_path)
    
    prompt = f"""You are an intelligent form-filling assistant.
Here is a JSON schema of the input fields found on a job application form:
{json.dumps(field_schema, indent=2)}

Here is the applicant's data:
{json.dumps(applicant_data, indent=2)}

Your task:
Map the applicant's data to the correct form field 'name'. 
CRITICAL RULE: The keys in your JSON output MUST be exactly the 'name' attribute from the schema.
DO NOT use the human-readable 'label' as the key. 
If a field asks for a Resume or CV, map it to the applicant's resume path.

Respond ONLY with a raw JSON object where the keys are the exact 'name' attributes from the schema, and the values are the corresponding data to fill in.
"""

    messages = [{"role": "user", "content": prompt}]
    response_text = ai_completion(ai_client, messages, stream=False)
    
    mapping = {}
    try:
        clean_text = response_text.replace("```json", "").replace("```", "").strip()
        mapping = json.loads(clean_text)
        print_lg(f"AI Field Mapping Strategy: {json.dumps(mapping, indent=2)}")
    except Exception as e:
        print_lg(f"Failed to parse AI response as JSON: {e}")
        return False

    for name_attr, value_to_fill in mapping.items():
        if not value_to_fill: continue
        try:
            elements = driver.find_elements(By.NAME, name_attr)
            if not elements:
                elements = driver.find_elements(By.ID, name_attr)
            if not elements: continue
            
            element = elements[0]
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
            time.sleep(0.3)
            
            element_type = element.get_attribute("type")
            tag_name = element.tag_name.lower()
            
            if element_type == "hidden":
                try:
                    parent = element.find_element(By.XPATH, "..")
                    search_box = parent.find_element(By.CSS_SELECTOR, "input.search")
                    driver.execute_script("arguments[0].click();", search_box)
                    time.sleep(0.3)
                    search_box.send_keys(str(value_to_fill))
                    time.sleep(0.3)
                    search_box.send_keys(Keys.ENTER)
                except Exception:
                    driver.execute_script("arguments[0].value = arguments[1];", element, str(value_to_fill))
                    driver.execute_script("arguments[0].dispatchEvent(new Event('change', { bubbles: true }));", element)
            elif element_type == "file":
                element.send_keys(str(value_to_fill))
            elif element_type in ["checkbox", "radio"]:
                if not element.is_selected():
                    driver.execute_script("arguments[0].click();", element)
            elif tag_name == "select":
                from selenium.webdriver.support.ui import Select
                Select(element).select_by_value(str(value_to_fill))
            else:
                element.clear()
                element.send_keys(str(value_to_fill))
                
            print_lg(f"Successfully filled field '{name_attr}'")
        except Exception as e:
            print_lg(f"Could not fill field '{name_attr}': {e}")
            
    print_lg("Form filling complete! Triggering manual review popup.")
    
    # Popup for manual review before submit
    root = tk.Tk()
    root.withdraw()
    result = messagebox.askyesno(
        "Review Application", 
        "The AI has filled the external application form.\nPlease review the browser window.\n\nClick 'Yes' when you are ready to auto-submit, or 'No' to skip auto-submit.",
        icon='info'
    )
    root.destroy()
    
    if result:
        try:
            submit_btn = driver.find_element(By.XPATH, "//button[.//span[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'submit')] or contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'apply')]")
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", submit_btn)
            time.sleep(1)
            driver.execute_script("arguments[0].click();", submit_btn)
            print_lg("Submit button clicked! Waiting 5 seconds...")
            time.sleep(5)
            return True
        except Exception as e:
            print_lg(f"Could not auto-click submit button: {e}")
            return False
    else:
        print_lg("User chose to skip auto-submit. You can manually submit in the browser.")
        return True
