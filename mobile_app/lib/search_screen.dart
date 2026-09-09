import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/product_api.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';

import 'components/colors.dart';
import 'components/product_card.dart';

class SearchScreen extends StatefulWidget {
  const SearchScreen({super.key});

  @override
  State<SearchScreen> createState() => _SearchScreenState();
}

class _SearchScreenState extends State<SearchScreen> {
  final _controller = TextEditingController();
  ProductApi? _api;
  Timer? _debounce;
  Future<List<StoreProduct>>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= ProductApi(context.read<AuthState>().client);
  }

  void _onChanged(String value) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 400), () {
      final query = value.trim();
      setState(() {
        _future = query.isEmpty ? null : _api!.search(query: query);
      });
    });
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      resizeToAvoidBottomInset: false,
      appBar: SearchAppBar(controller: _controller, onChanged: _onChanged),
      body: SafeArea(
        child: _future == null
            ? Center(
                child: Text(
                  context.tr('search.through'),
                  style: const TextStyle(color: Color(0xff8F959E), fontSize: 20),
                ),
              )
            : FutureBuilder<List<StoreProduct>>(
                future: _future,
                builder: (context, snapshot) {
                  if (snapshot.connectionState == ConnectionState.waiting) {
                    return const Center(child: CircularProgressIndicator());
                  }
                  if (snapshot.hasError) {
                    return Center(child: Text(context.tr('search.error')));
                  }
                  final results = snapshot.data ?? const [];
                  if (results.isEmpty) {
                    return Center(child: Text(context.tr('search.noResults')));
                  }
                  return GridView.builder(
                    padding: const EdgeInsets.symmetric(horizontal: 20.0, vertical: 20.0),
                    itemCount: results.length,
                    gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                      crossAxisCount: 3,
                      mainAxisExtent: 250,
                      crossAxisSpacing: 15.0,
                      mainAxisSpacing: 15.0,
                    ),
                    itemBuilder: (context, index) => ProductCard(product: results[index]),
                  );
                },
              ),
      ),
    );
  }
}

class SearchAppBar extends StatelessWidget implements PreferredSizeWidget {
  const SearchAppBar({super.key, required this.controller, required this.onChanged});

  final TextEditingController controller;
  final ValueChanged<String> onChanged;

  @override
  Widget build(BuildContext context) {
    const inputBorder = OutlineInputBorder(
        borderRadius: BorderRadius.all(Radius.circular(10.0)),
        borderSide: BorderSide(width: 0, color: Colors.transparent));
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: context.theme.appBarTheme.systemOverlayStyle!,
      child: Container(
        alignment: Alignment.bottomLeft,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 25, 20, 0),
          child: Row(
            children: [
              Hero(
                tag: 'search_back',
                child: Material(
                  color: Colors.transparent,
                  child: InkWell(
                    borderRadius: const BorderRadius.all(Radius.circular(50)),
                    onTap: () => Navigator.pop(context),
                    child: Ink(
                      width: 45,
                      height: 45,
                      decoration: ShapeDecoration(
                        color: context.theme.cardColor,
                        shape: const CircleBorder(),
                      ),
                      child: const Icon(Icons.arrow_back_outlined),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 12.0),
              Expanded(
                child: Hero(
                  tag: 'search',
                  child: Material(
                    color: Colors.transparent,
                    child: TextField(
                      controller: controller,
                      autofocus: true,
                      onChanged: onChanged,
                      decoration: InputDecoration(
                          filled: true,
                          hintText: context.tr('search.short'),
                          contentPadding: EdgeInsets.zero,
                          border: inputBorder,
                          enabledBorder: inputBorder,
                          focusedBorder: inputBorder,
                          hintStyle: TextStyle(color: ColorConstant.manatee),
                          fillColor: context.theme.cardColor,
                          prefixIcon: Icon(Icons.search, color: ColorConstant.manatee)),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Size get preferredSize => const Size.fromHeight(kToolbarHeight);
}
