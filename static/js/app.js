/**
 * @file app.js
 * @description Client-side controller for CoffeeExpress customer storefront.
 * Handles asynchronous catalog hydration, dynamic DOM rendering,
 * category filtering, drink customization logic, in-memory shopping cart operations,
 * and form validation for RESTful order submission.
 *
 * Tech Stack: Vanilla JavaScript (ES6+), Fetch API, Bootstrap 5 Modals.
 */

document.addEventListener('DOMContentLoaded', () => {
    // =========================================================================
    // 1. APPLICATION STATE
    // =========================================================================

    /** @type {Array<Object>} Cached product catalog fetched from server */
    let catalog = [];

    /** @type {Array<Object>} Current active customer shopping cart items */
    let cart = [];

    /** @type {string} Currently selected category filter: 'Всі' | 'Кава' | 'Десерти' */
    let activeCategory = 'Всі';

    /** @type {Object|null} Reference to catalog item currently opened in customization modal */
    let currentCustomItem = null;

    // =========================================================================
    // 2. DOM CACHE & ELEMENT SELECTORS
    // =========================================================================

    const productsGrid = document.getElementById('productsGrid');
    const categoryButtons = document.querySelectorAll('.category-filter-btn');
    const cartCountBadge = document.getElementById('cartCountBadge');

    // Cart modal elements
    const cartEmptyMessage = document.getElementById('cartEmptyMessage');
    const cartContentWrapper = document.getElementById('cartContentWrapper');
    const cartTableBody = document.getElementById('cartTableBody');
    const cartTotalSum = document.getElementById('cartTotalSum');

    // Order checkout form elements
    const checkoutForm = document.getElementById('checkoutForm');
    const submitOrderBtn = document.getElementById('submitOrderBtn');
    const submitSpinner = document.getElementById('submitSpinner');
    const orderErrorAlert = document.getElementById('orderErrorAlert');
    const orderSuccessWrapper = document.getElementById('orderSuccessWrapper');
    const successOrderId = document.getElementById('successOrderId');

    // Beverage customization modal elements
    const customizeModalEl = document.getElementById('customizeModal');
    const customizeModal = new bootstrap.Modal(customizeModalEl);
    const customItemImage = document.getElementById('customItemImage');
    const customItemName = document.getElementById('customItemName');
    const customBasePrice = document.getElementById('customBasePrice');
    const customCalculatedPrice = document.getElementById('customCalculatedPrice');
    const confirmCustomAddBtn = document.getElementById('confirmCustomAddBtn');

    // =========================================================================
    // 3. CATALOG FETCHING & RENDERING PIPELINE
    // =========================================================================

    /**
     * Asynchronously loads menu items from the REST API endpoint.
     * Updates catalog state and triggers initial DOM rendering.
     *
     * @async
     * @returns {Promise<void>}
     */
    async function fetchProducts() {
        try {
            const response = await fetch('/api/products');
            if (!response.ok) {
                throw new Error(`Server returned HTTP status ${response.status}`);
            }
            catalog = await response.json();
            renderProducts();
        } catch (error) {
            // Render user-friendly error state on network or server failure
            productsGrid.innerHTML = `
                <div class="col-12 text-center py-5">
                    <div class="alert alert-danger d-inline-block shadow-sm">
                        <i class="bi bi-exclamation-octagon-fill me-2"></i>
                        Помилка завантаження каталогу: ${error.message}
                    </div>
                </div>
            `;
        }
    }

    /**
     * Renders product cards according to the active category filter.
     * Utilizes semantic card layouts with lazy image loading and event delegation.
     *
     * @returns {void}
     */
    function renderProducts() {
        const filtered = catalog.filter(item =>
            (activeCategory === 'Всі' || item.category === activeCategory)
            && (!onlySaved || saved.has(item.id)));
        if (filtered.length === 0) {
            productsGrid.innerHTML = '<div class="message"><h3>Тут поки порожньо</h3><p>Натисни сердечко на картці, щоб зберегти товар.</p><button class="solid">Показати все меню</button></div>';
            productsGrid.querySelector('button').onclick = () => categoryButtons[0].click();
            return;
        }
        productsGrid.innerHTML = filtered.map(item => `
            <article class="product-card">
                <div class="photo">
                    <img src="${item.image_url}" alt="${item.name}" loading="lazy">
                    <button class="round save" aria-pressed="${saved.has(item.id)}" aria-label="Обране · ${item.name}">
                        <i class="bi bi-heart${saved.has(item.id) ? '-fill' : ''}"></i>
                    </button>
                </div>
                <div class="copy">
                    <h3>${item.name}</h3>
                    <p>${item.description || ''}</p>
                    <div class="line">
                        <strong>${item.price} грн</strong>
                        <button class="solid open-customize-btn" data-id="${item.id}">
                            <i class="bi bi-plus-lg"></i> ${item.category === 'Кава' ? 'Обрати' : 'У кошик'}
                        </button>
                    </div>
                </div>
            </article>
        `).join('');
        productsGrid.querySelectorAll('.save').forEach((btn, index) => {
            btn.onclick = () => {
                const id = filtered[index].id;
                if (saved.has(id)) saved.delete(id);
                else saved.add(id);
                try { localStorage.setItem('coffee-saved', JSON.stringify([...saved])); }
                catch { /* Session-only favorites when storage is disabled. */ }
                btn.setAttribute('aria-pressed', saved.has(id));
                btn.firstElementChild.classList.toggle('bi-heart-fill', saved.has(id));
                syncSaved();
                if (onlySaved) renderProducts();
            };
        });
        document.querySelectorAll('.open-customize-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const id = parseInt(btn.getAttribute('data-id'), 10);
                openCustomizer(id);
            });
        });
    }

    // =========================================================================
    // 4. CATEGORY FILTER NAVIGATION
    // =========================================================================

    const favorites = document.getElementById('favorites');
    let saved = new Set();
    let onlySaved = false;
    try { saved = new Set(JSON.parse(localStorage.getItem('coffee-saved') || '[]')); }
    catch { /* Storage may be unavailable. */ }

    function syncSaved() {
        favorites.setAttribute('aria-pressed', onlySaved);
        favorites.firstElementChild.classList.toggle('bi-heart-fill', saved.size > 0);
        document.getElementById('menuTitle').textContent = onlySaved ? 'Обране' : 'Меню кав’ярні';
        categoryButtons.forEach(b => {
            const active = !onlySaved && b.dataset.category === activeCategory;
            b.classList.toggle('active', active);
            b.setAttribute('aria-pressed', active);
        });
    }
    syncSaved();
    favorites.onclick = () => {
        onlySaved = !onlySaved;
        activeCategory = 'Всі';
        syncSaved();
        renderProducts();
        document.getElementById('menu').scrollIntoView();
    };
    categoryButtons.forEach(btn => {
        btn.onclick = () => {
            onlySaved = false;
            activeCategory = btn.dataset.category;
            syncSaved();
            renderProducts();
        };
    });
    document.querySelectorAll('.times button').forEach(btn => {
        btn.onclick = () => { document.getElementById('pickupTime').value = btn.textContent; };
    });
    let noticeTimer;

    /**
     * Prepares and opens customization dialog for coffee or directly adds pastries.
     *
     * @param {number} productId - Target item identifier from catalog
     */
    function openCustomizer(productId) {
        currentCustomItem = catalog.find(i => i.id === productId);
        if (!currentCustomItem) return;

        // Desserts require no milk or syrup options; added immediately
        if (currentCustomItem.category !== 'Кава') {
            addItemToCart({
                id: currentCustomItem.id,
                name: currentCustomItem.name,
                details: 'Класична порція',
                price: currentCustomItem.price,
                quantity: 1
            });
            return;
        }

        // Hydrate coffee customization modal dialog
        customItemImage.src = currentCustomItem.image_url;
        customItemName.textContent = currentCustomItem.name;
        customBasePrice.textContent = `Базова ціна: ${currentCustomItem.price.toFixed(2)} грн`;

        // Reset radio buttons to default presets
        document.getElementById('sizeM').checked = true;
        document.getElementById('milkRegular').checked = true;
        document.getElementById('syrupNone').checked = true;

        recalcCustomPrice();
        customizeModal.show();
    }

    /**
     * Dynamically calculates item price based on selected modifiers in real-time.
     *
     * @returns {number} Computed total item cost
     */
    function recalcCustomPrice() {
        if (!currentCustomItem) return 0;

        let total = currentCustomItem.price;
        const selectedSize = document.querySelector('input[name="itemSize"]:checked');
        const selectedMilk = document.querySelector('input[name="milkType"]:checked');
        const selectedSyrup = document.querySelector('input[name="syrupType"]:checked');

        if (selectedSize) total += parseFloat(selectedSize.getAttribute('data-cost'));
        if (selectedMilk) total += parseFloat(selectedMilk.getAttribute('data-cost'));
        if (selectedSyrup) total += parseFloat(selectedSyrup.getAttribute('data-cost'));

        customCalculatedPrice.textContent = `${total.toFixed(2)} грн`;
        return total;
    }

    // Attach real-time price recalculation listeners to modifier radio chips
    document.querySelectorAll('#customizeModal input[type="radio"]').forEach(radio => {
        radio.addEventListener('change', recalcCustomPrice);
    });

    // Confirm button click handler in customization modal
    confirmCustomAddBtn.addEventListener('click', () => {
        if (!currentCustomItem) return;

        const size = document.querySelector('input[name="itemSize"]:checked').value;
        const milk = document.querySelector('input[name="milkType"]:checked').value;
        const syrup = document.querySelector('input[name="syrupType"]:checked').value;
        const finalPrice = recalcCustomPrice();

        const details = `${size} · ${milk} молоко · ${syrup}`;

        addItemToCart({
            id: currentCustomItem.id,
            name: currentCustomItem.name,
            details: details,
            price: finalPrice,
            quantity: 1
        });

        customizeModal.hide();
    });

    // =========================================================================
    // 6. SHOPPING CART STATE MANAGEMENT
    // =========================================================================

    /**
     * Appends an item to cart or increments quantity if identical modifier exists.
     * Triggers micro-interaction badge bounce animation.
     *
     * @param {Object} itemObj - Item with id, name, details, price, quantity
     */
    function addItemToCart(itemObj) {
        const existing = cart.find(i => i.id === itemObj.id && i.details === itemObj.details);
        if (existing) {
            existing.quantity += 1;
        } else {
            cart.push(itemObj);
        }

        // Trigger visual pulse animation on navigation badge
        const notice = document.getElementById('notice');
        notice.textContent = itemObj.name + ' · Додано в кошик';
        notice.classList.add('show');
        clearTimeout(noticeTimer);
        noticeTimer = setTimeout(() => notice.classList.remove('show'), 2000);
        updateCartUI();
    }

    /**
     * Increments or decrements item quantity; removes if count drops to zero.
     *
     * @param {number} index - Index of element in cart array
     * @param {number} delta - Quantity step (+1 or -1)
     */
    function changeQuantity(index, delta) {
        cart[index].quantity += delta;
        if (cart[index].quantity <= 0) {
            cart.splice(index, 1);
        }
        updateCartUI();
    }

    /**
     * Removes specified element from cart array.
     *
     * @param {number} index - Index of element to delete
     */
    function removeFromCart(index) {
        cart.splice(index, 1);
        updateCartUI();
    }

    /**
     * Calculates total order amount across all items.
     *
     * @returns {number} Sum of all items multiplied by their quantity
     */
    function calculateTotal() {
        return cart.reduce((sum, item) => sum + (item.price * item.quantity), 0);
    }

    /**
     * Synchronizes DOM representations with internal cart state.
     */
    function updateCartUI() {
        const totalItemsCount = cart.reduce((acc, item) => acc + item.quantity, 0);
        cartCountBadge.textContent = totalItemsCount;

        if (cart.length === 0) {
            cartEmptyMessage.classList.remove('d-none');
            cartContentWrapper.classList.add('d-none');
            return;
        }

        cartEmptyMessage.classList.add('d-none');
        cartContentWrapper.classList.remove('d-none');

        cartTableBody.innerHTML = cart.map((item, index) => `
            <div class="basket-item">
                <img src="${catalog.find(product => product.id === item.id).image_url}" alt="">
                <div><strong>${item.name}</strong><p>${item.details}</p></div>
                <button class="delete-item-btn" data-index="${index}" aria-label="Видалити"><i class="bi bi-trash3"></i></button>
                <div class="line">
                    <div class="step">
                        <button class="qty-decrease-btn" aria-label="Зменшити кількість" data-index="${index}">−</button>
                        <b>${item.quantity}</b>
                        <button class="qty-increase-btn" aria-label="Збільшити кількість" data-index="${index}">+</button>
                    </div>
                    <strong>${item.price * item.quantity} грн</strong>
                </div>
            </div>
        `).join('');
        cartTotalSum.textContent = `${calculateTotal()} грн`;

        document.querySelectorAll('.qty-decrease-btn').forEach(btn => {
            btn.addEventListener('click', () => changeQuantity(parseInt(btn.getAttribute('data-index'), 10), -1));
        });
        document.querySelectorAll('.qty-increase-btn').forEach(btn => {
            btn.addEventListener('click', () => changeQuantity(parseInt(btn.getAttribute('data-index'), 10), 1));
        });
        document.querySelectorAll('.delete-item-btn').forEach(btn => {
            btn.addEventListener('click', () => removeFromCart(parseInt(btn.getAttribute('data-index'), 10)));
        });
    }

    // =========================================================================
    // 7. ORDER CHECKOUT & REST API SUBMISSION
    // =========================================================================

    /**
     * Handles checkout form submission, validates inputs, and sends POST /api/orders.
     */
    checkoutForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (submitOrderBtn.disabled || !cart.length) return;
        orderErrorAlert.classList.add('d-none');

        const customerName = document.getElementById('customerName').value.trim();
        const customerPhone = document.getElementById('customerPhone').value.trim();
        const pickupTime = document.getElementById('pickupTime').value.trim();

        // Validation Step 1: Customer Name
        if (customerName.length < 2) {
            orderErrorAlert.textContent = "Вкажіть ваше ім'я (мінімум 2 символи).";
            orderErrorAlert.classList.remove('d-none');
            return;
        }

        // Validation Step 2: Contact Phone Format
        const phoneRegex = /^\+?\d{10,13}$/;
        const cleanPhone = customerPhone.replace(/[\s\-\(\)]/g, '');
        if (!phoneRegex.test(cleanPhone)) {
            orderErrorAlert.textContent = "Введіть коректний номер телефону (наприклад, +380XXXXXXXXX).";
            orderErrorAlert.classList.remove('d-none');
            return;
        }

        // Validation Step 3: Pickup Time Presence
        if (!pickupTime) {
            orderErrorAlert.textContent = "Оберіть бажаний час самовивозу замовлення.";
            orderErrorAlert.classList.remove('d-none');
            return;
        }

        // Prepare JSON payload according to REST API specification
        const orderPayload = {
            customer_name: customerName,
            customer_phone: cleanPhone,
            pickup_time: pickupTime,
            items: cart,
            total_price: calculateTotal()
        };

        // UI loading state feedback
        submitOrderBtn.disabled = true;
        cartTableBody.inert = true;
        document.querySelector('#cartModal .btn-close').disabled = true;
        submitSpinner.classList.remove('d-none');

        try {
            const response = await fetch('/api/orders', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(orderPayload)
            });

            const result = await response.json();
            if (!response.ok) {
                throw new Error(result.error || 'Помилка реєстрації замовлення на сервері.');
            }

            // Order registered successfully: purge cart and render success view
            cart = [];
            updateCartUI();
            checkoutForm.reset();
            cartEmptyMessage.classList.add('d-none');

            cartContentWrapper.classList.add('d-none');
            orderSuccessWrapper.classList.remove('d-none');
            successOrderId.textContent = `#${result.order_id}`;
        } catch (err) {
            orderErrorAlert.textContent = err.message;
            orderErrorAlert.classList.remove('d-none');
        } finally {
            cartTableBody.inert = false;
            document.querySelector('#cartModal .btn-close').disabled = false;
            submitOrderBtn.disabled = false;
            submitSpinner.classList.add('d-none');
        }
    });

    // Reset success banner state when modal is dismissed
    document.getElementById('cartModal').addEventListener('hidden.bs.modal', () => {
        orderSuccessWrapper.classList.add('d-none');
        successOrderId.textContent = '';
        orderErrorAlert.classList.add('d-none');
        updateCartUI();
    });

    // =========================================================================
    // 8. INITIAL APPLICATION HYDRATION
    // =========================================================================
    document.getElementById('cartModal').addEventListener('hide.bs.modal', event => {
        if (submitOrderBtn.disabled) event.preventDefault();
    });
    fetchProducts();
});
